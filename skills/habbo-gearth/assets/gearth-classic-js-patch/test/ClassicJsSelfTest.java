import gearth.app.protocol.connection.proxy.nitro.NitroPacketEvent;
import gearth.app.protocol.crypto.RC4;
import gearth.app.services.nitro.hotels.HabboClassicJs;

import java.io.ByteArrayOutputStream;
import java.lang.reflect.Field;
import java.nio.ByteBuffer;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.Arrays;
import java.util.Random;

/**
 * Offline checks for the Habbo Classic HTML5 RC4 sync patch.
 *
 * <p>Usage: java ... ClassicJsSelfTest [launcher.js outDir]. With both, writes patched-launcher.js and
 * hook-harness.js to outDir for node checks.
 */
public class ClassicJsSelfTest {

    private static int failures = 0;

    public static void main(String[] args) throws Exception {
        // Files are written only when an output folder is given (args[1]); the harness
        // contains this run's token, so keep it out of source folders.
        if (args.length > 1) {
            final Path outDir = Path.of(args[1]);
            checkRealLauncher(Path.of(args[0]), outDir);
            writeHookHarness(outDir);
        }
        checkUrlMatching();
        checkSession(false);
        checkSession(true);
        checkPassthrough();
        System.out.println(failures == 0 ? "ALL PASSED" : failures + " FAILED");
        System.exit(failures == 0 ? 0 : 1);
    }

    private static void check(boolean ok, String what) {
        System.out.println((ok ? "PASS " : "FAIL ") + what);
        if (!ok) failures++;
    }

    private static void checkRealLauncher(Path launcher, Path outDir) throws Exception {
        final byte[] original = Files.readAllBytes(launcher);
        final byte[] patched = HabboClassicJs.patchLauncher(original);
        check(patched != null, "real launcher: patched");
        if (patched == null) return;
        final String text = new String(patched, StandardCharsets.UTF_8);
        check(text.split("GEARTH_CLJS_RC4", -1).length - 1 == 1, "real launcher: one hook");
        check(patched.length > original.length, "real launcher: grew");
        Files.write(outDir.resolve("patched-launcher.js"), patched);
        check(HabboClassicJs.isLauncherScript("images.habbo.com",
                "/habbo-clients/classic-js/prod/119_classic-js-1cffb05d3688/habbo-air/HabboAirLauncher.browser.js?x=1"),
                "launcher URL match");
        check(!HabboClassicJs.isLauncherScript("www.habbo.com",
                "/habbo-clients/classic-js/prod/x/habbo-air/HabboAirLauncher.browser.js"), "launcher URL: wrong host");
    }

    /** A tiny script with the same shape as the client, for a behaviour test in node. */
    private static void writeHookHarness(Path outDir) throws Exception {
        final String fake = "class Conn{constructor(ws){this._a=0;this._sock={_x:1,_ws:ws}}"
                + "setEncryption(e,r){this.out=e,this.in=r}}"
                + "class Rc4{constructor(seed){this._i=0;this._j=0;this._s=[];this._m=[];"
                + "for(let k=0;k<256;k++)this._s[k]=(k*seed+7)&255}}";
        final byte[] patched = HabboClassicJs.patchLauncher(fake.getBytes(StandardCharsets.UTF_8));
        final String harness = new String(patched, StandardCharsets.UTF_8)
                + "\nglobalThis.WebSocket=class{constructor(){this.readyState=1;this.sent=[]}send(b){this.sent.push(b)}};"
                + "\nconst ws=new WebSocket();const c=new Conn(ws);c.setEncryption(new Rc4(3),new Rc4(5));"
                + "\nconst b=ws.sent[0];"
                + "\nconsole.log(JSON.stringify({frames:ws.sent.length,len:b.length,magic:String.fromCharCode(...b.slice(0,15)),"
                + "token:Buffer.from(b.slice(16,48)).toString('hex'),flags:b[48],out5:b[49+5],in5:b[305+5],"
                + "kept:c.out instanceof Rc4&&c.in instanceof Rc4}));"
                + "\nconst ws2=new WebSocket();const c2=new Conn(ws2);c2.setEncryption(new Rc4(3),null);"
                + "\nconsole.log(JSON.stringify({frames:ws2.sent.length,len:ws2.sent[0].length,flags:ws2.sent[0][48]}));";
        Files.writeString(outDir.resolve("hook-harness.js"), harness);
        Files.writeString(outDir.resolve("hook-expected.txt"), token() + "\n");
    }

    private static void checkUrlMatching() {
        final HabboClassicJs hotel = new HabboClassicJs();
        check(hotel.hasWebsocket("wss://game-us.habbo.com:30001/websocket"), "ws URL: game-us");
        check(hotel.hasWebsocket("wss://game-fi.habbo.fi:30001/websocket"), "ws URL: game-fi");
        check(hotel.hasWebsocket("wss://game-br.habbo.com.br:30001/websocket"), "ws URL: game-br");
        check(!hotel.hasWebsocket("wss://evil.example/websocket"), "ws URL: other host");
        check(!hotel.hasWebsocket("wss://game-us.habbo.com.evil.example:30001/websocket"), "ws URL: suffix trick");
    }

    // ---- simulated session ----

    private static byte[] packet(int header, byte[] payload) {
        final ByteBuffer b = ByteBuffer.allocate(4 + 2 + payload.length);
        b.putInt(2 + payload.length).putShort((short) header).put(payload);
        return b.array();
    }

    private static byte[] str(String s) {
        final byte[] v = s.getBytes(StandardCharsets.UTF_8);
        return ByteBuffer.allocate(2 + v.length).putShort((short) v.length).put(v).array();
    }

    private static byte[] concat(byte[]... parts) {
        final ByteArrayOutputStream out = new ByteArrayOutputStream();
        for (byte[] p : parts) out.writeBytes(p);
        return out.toByteArray();
    }

    private static String hex(int n, Random r) {
        final StringBuilder sb = new StringBuilder();
        for (int i = 0; i < n; i++) sb.append("0123456789abcdef".charAt(r.nextInt(16)));
        return sb.toString();
    }

    private static int[] sbox(Random r) {
        final RC4 rc4 = new RC4(("k" + r.nextLong()).getBytes(StandardCharsets.US_ASCII));
        return Arrays.copyOf(rc4.getState(), 256);
    }

    private static String token() throws Exception {
        final Field f = HabboClassicJs.class.getDeclaredField("TOKEN");
        f.setAccessible(true);
        return java.util.HexFormat.of().formatHex((byte[]) f.get(null));
    }

    private static byte[] controlFrame(int[] out, int[] in) throws Exception {
        final byte[] magic = "GEARTH_CLJS_RC4\0".getBytes(StandardCharsets.US_ASCII);
        final byte[] tok = java.util.HexFormat.of().parseHex(token());
        final ByteArrayOutputStream b = new ByteArrayOutputStream();
        b.writeBytes(magic);
        b.writeBytes(tok);
        b.write(in == null ? 1 : 3);
        for (int v : out) b.write(v);
        if (in != null) for (int v : in) b.write(v);
        return b.toByteArray();
    }

    private static NitroPacketEvent ev(byte[] b) {
        return new NitroPacketEvent(b);
    }

    private static void checkSession(boolean serverBytesBeforeKey) throws Exception {
        final String tag = serverBytesBeforeKey ? "session+early: " : "session: ";
        final Random r = new Random(serverBytesBeforeKey ? 2 : 1);
        final HabboClassicJs.ClassicJsModifier m = new HabboClassicJs.ClassicJsModifier();

        // Plain handshake.
        final byte[] hello = packet(4000, str("119_classic-js-1cffb05d3688"));
        NitroPacketEvent e = ev(hello);
        m.clientToGearth(e);
        check(Arrays.equals(e.buffer, hello) && !e.cancel && !e.bypass, tag + "ClientHello untouched");

        final byte[] serverInit = packet(1000, concat(str(hex(512, r)), str(hex(512, r))));
        e = ev(serverInit);
        m.serverToGearth(e);
        check(Arrays.equals(e.buffer, serverInit), tag + "InitDiffie event untouched");

        final byte[] clientComplete = packet(3029, str(hex(512, r)));
        e = ev(clientComplete);
        m.clientToGearth(e);
        check(Arrays.equals(e.buffer, clientComplete), tag + "client CompleteDiffie untouched");

        final byte[] serverComplete = packet(1001, concat(str(hex(512, r)), new byte[]{1}));
        if (serverBytesBeforeKey) {
            // Live server split this packet over two websocket frames (256 + 265).
            final byte[] a = Arrays.copyOfRange(serverComplete, 0, 256);
            final byte[] b = Arrays.copyOfRange(serverComplete, 256, serverComplete.length);
            e = ev(a);
            m.serverToGearth(e);
            check(Arrays.equals(e.buffer, a) && !e.bypass, tag + "server CompleteDiffie part 1 untouched");
            e = ev(b);
            m.serverToGearth(e);
            check(Arrays.equals(e.buffer, b) && !e.bypass, tag + "server CompleteDiffie part 2 untouched");
        } else {
            e = ev(serverComplete);
            m.serverToGearth(e);
            check(Arrays.equals(e.buffer, serverComplete), tag + "server CompleteDiffie untouched");
        }

        // Real ciphers of both ends.
        final int[] outBox = sbox(r), inBox = sbox(r);
        final RC4 clientOut = new RC4(Arrays.copyOf(outBox, 256), 0, 0);   // client encrypts with this
        final RC4 clientIn = new RC4(Arrays.copyOf(inBox, 256), 0, 0);     // client decrypts with this
        final RC4 serverOut = new RC4(Arrays.copyOf(inBox, 256), 0, 0);    // server encrypts to client
        final RC4 serverIn = new RC4(Arrays.copyOf(outBox, 256), 0, 0);    // server decrypts from client

        if (serverBytesBeforeKey) {
            // Server sends encrypted data before the control frame reaches G-Earth.
            final byte[] earlyPlain = packet(2000, str("early"));
            final byte[] early = serverOut.cipher(earlyPlain);
            e = ev(early);
            m.serverToGearth(e);
            check(e.bypass && Arrays.equals(e.buffer, early), tag + "early server bytes bypassed raw");
            final NitroPacketEvent toClient = ev(e.buffer);
            m.gearthToClient(toClient);
            check(Arrays.equals(toClient.buffer, early), tag + "early bytes reach client unchanged");
            check(Arrays.equals(clientIn.cipher(toClient.buffer), earlyPlain), tag + "client decodes early bytes");
        }

        e = ev(controlFrame(outBox, inBox));
        m.clientToGearth(e);
        check(e.cancel, tag + "control frame dropped");

        // Client -> server.
        for (int i = 0; i < 3; i++) {
            final byte[] plain = packet(1878 + i, str("ticket-" + i + "-" + hex(20, r)));
            final byte[] wire = clientOut.cipher(plain);
            e = ev(wire);
            m.clientToGearth(e);
            check(Arrays.equals(e.buffer, plain), tag + "c2s decrypted #" + i);
            final NitroPacketEvent toServer = ev(e.buffer);
            m.gearthToServer(toServer);
            check(Arrays.equals(serverIn.cipher(toServer.buffer), plain), tag + "c2s server decodes #" + i);
        }

        // G-Earth injects one packet to the server: both sides must stay in sync.
        final byte[] injected = packet(777, str("injected"));
        final NitroPacketEvent inj = ev(injected);
        m.gearthToServer(inj);
        check(Arrays.equals(serverIn.cipher(inj.buffer), injected), tag + "injected c2s decodes on server");
        final byte[] after = packet(1500, str("after-inject"));
        e = ev(clientOut.cipher(after));
        m.clientToGearth(e);
        final NitroPacketEvent fwd = ev(e.buffer);
        m.gearthToServer(fwd);
        check(Arrays.equals(serverIn.cipher(fwd.buffer), after), tag + "c2s still in sync after inject");

        // Server -> client, with one packet blocked by G-Earth.
        for (int i = 0; i < 3; i++) {
            final byte[] plain = packet(3000 + i, str("srv-" + i + "-" + hex(30, r)));
            e = ev(serverOut.cipher(plain));
            m.serverToGearth(e);
            check(Arrays.equals(e.buffer, plain), tag + "s2c decrypted #" + i);
            if (i == 1) continue; // blocked: never sent to the client
            final NitroPacketEvent toClient = ev(e.buffer);
            m.gearthToClient(toClient);
            check(Arrays.equals(clientIn.cipher(toClient.buffer), plain), tag + "s2c client decodes #" + i);
        }
    }

    private static void checkPassthrough() throws Exception {
        final Random r = new Random(3);
        final HabboClassicJs.ClassicJsModifier m = new HabboClassicJs.ClassicJsModifier();
        m.clientToGearth(ev(packet(4000, str("119"))));
        m.clientToGearth(ev(packet(3029, str(hex(512, r)))));
        final byte[] serverComplete = packet(1001, concat(str(hex(512, r)), new byte[]{1}));
        m.serverToGearth(ev(Arrays.copyOfRange(serverComplete, 0, 256)));
        m.serverToGearth(ev(Arrays.copyOfRange(serverComplete, 256, serverComplete.length)));
        final byte[] cipher = new byte[40];
        r.nextBytes(cipher);
        NitroPacketEvent e = ev(cipher);
        m.clientToGearth(e);
        check(e.bypass && Arrays.equals(e.buffer, cipher), "passthrough: client bytes bypassed raw");
        final NitroPacketEvent out = ev(cipher);
        m.gearthToServer(out);
        check(Arrays.equals(out.buffer, cipher), "passthrough: not re-encrypted to server");
        e = ev(cipher.clone());
        m.serverToGearth(e);
        check(e.bypass, "passthrough: server bytes bypassed");
        final NitroPacketEvent in = ev(cipher.clone());
        m.gearthToClient(in);
        check(Arrays.equals(in.buffer, cipher), "passthrough: not re-encrypted to client");
    }
}
