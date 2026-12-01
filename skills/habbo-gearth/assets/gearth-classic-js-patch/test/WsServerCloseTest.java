import com.github.monkeywie.proxyee.intercept.HttpProxyIntercept;
import com.github.monkeywie.proxyee.intercept.HttpProxyInterceptInitializer;
import com.github.monkeywie.proxyee.intercept.HttpProxyInterceptPipeline;
import com.github.monkeywie.proxyee.server.HttpProxyServer;

import java.io.InputStream;
import java.io.OutputStream;
import java.net.InetSocketAddress;
import java.net.ProxySelector;
import java.net.ServerSocket;
import java.net.Socket;
import java.net.URI;
import java.net.http.HttpClient;
import java.net.http.WebSocket;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.util.Base64;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.TimeUnit;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

/**
 * Offline check: the websocket server drops TCP without a close frame (like a hotel
 * maintenance break). The proxy must call onWebsocketClose, so G-Earth reports the
 * disconnect. Prints PASS or FAIL and exits 0 or 1.
 */
public class WsServerCloseTest {

    public static void main(String[] args) throws Exception {
        CountDownLatch closed = new CountDownLatch(1);
        CountDownLatch upgraded = new CountDownLatch(1);

        // 1. A websocket server that accepts the upgrade, then drops TCP after 500 ms.
        ServerSocket server = new ServerSocket(0);
        Thread serverThread = new Thread(() -> {
            try (Socket s = server.accept()) {
                InputStream in = s.getInputStream();
                StringBuilder head = new StringBuilder();
                while (!head.toString().endsWith("\r\n\r\n")) {
                    int b = in.read();
                    if (b < 0) return;
                    head.append((char) b);
                }
                Matcher m = Pattern.compile("(?i)Sec-WebSocket-Key:\\s*(\\S+)").matcher(head);
                if (!m.find()) return;
                String accept = Base64.getEncoder().encodeToString(MessageDigest.getInstance("SHA-1")
                        .digest((m.group(1) + "258EAFA5-E914-47DA-95CA-C5AB0DC85B11").getBytes(StandardCharsets.US_ASCII)));
                OutputStream out = s.getOutputStream();
                out.write(("HTTP/1.1 101 Switching Protocols\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n"
                        + "Sec-WebSocket-Accept: " + accept + "\r\n\r\n").getBytes(StandardCharsets.US_ASCII));
                out.flush();
                upgraded.countDown();
                Thread.sleep(500);
                // Leaving the try block closes the socket: no close frame is sent.
            } catch (Exception e) {
                e.printStackTrace();
            }
        });
        serverThread.setDaemon(true);
        serverThread.start();

        // 2. The proxy, with an intercept that records the websocket close.
        int proxyPort;
        try (ServerSocket probe = new ServerSocket(0)) {
            proxyPort = probe.getLocalPort();
        }
        HttpProxyServer proxy = new HttpProxyServer().proxyInterceptInitializer(new HttpProxyInterceptInitializer() {
            @Override
            public void init(HttpProxyInterceptPipeline pipeline) {
                pipeline.addLast(new HttpProxyIntercept() {
                    @Override
                    public void onWebsocketClose(HttpProxyInterceptPipeline p) {
                        closed.countDown();
                        p.websocketClose();
                    }
                });
            }
        });
        proxy.startAsync("127.0.0.1", proxyPort).toCompletableFuture().get(10, TimeUnit.SECONDS);

        // 3. A websocket client through the proxy.
        HttpClient client = HttpClient.newBuilder()
                .proxy(ProxySelector.of(new InetSocketAddress("127.0.0.1", proxyPort)))
                .build();
        CountDownLatch clientClosed = new CountDownLatch(1);
        client.newWebSocketBuilder()
                .buildAsync(URI.create("ws://127.0.0.1:" + server.getLocalPort() + "/websocket"),
                        new WebSocket.Listener() {
                            @Override
                            public java.util.concurrent.CompletionStage<?> onClose(WebSocket ws, int code, String reason) {
                                clientClosed.countDown();
                                return null;
                            }

                            @Override
                            public void onError(WebSocket ws, Throwable error) {
                                clientClosed.countDown();
                            }
                        })
                .get(10, TimeUnit.SECONDS);

        boolean didUpgrade = upgraded.await(5, TimeUnit.SECONDS);
        boolean proxyClose = closed.await(5, TimeUnit.SECONDS);
        boolean browserClose = clientClosed.await(5, TimeUnit.SECONDS);
        System.out.println("upgraded=" + didUpgrade + " onWebsocketClose=" + proxyClose
                + " clientSideClosed=" + browserClose);
        proxy.close();
        server.close();
        boolean ok = didUpgrade && proxyClose && browserClose;
        System.out.println(ok ? "PASS" : "FAIL");
        System.exit(ok ? 0 : 1);
    }
}
