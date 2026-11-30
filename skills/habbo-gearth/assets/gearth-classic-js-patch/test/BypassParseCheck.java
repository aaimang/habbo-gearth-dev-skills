import gearth.app.protocol.connection.proxy.nitro.os.macos.NitroMacOS;

import java.lang.reflect.Method;
import java.util.List;

/** Read-only check of the patched NitroMacOS networksetup parsing. Changes no settings. */
public class BypassParseCheck {

    public static void main(String[] args) throws Exception {
        final Method services = NitroMacOS.class.getDeclaredMethod("networkServices");
        final Method bypass = NitroMacOS.class.getDeclaredMethod("bypassDomains", String.class);
        final Method uses = NitroMacOS.class.getDeclaredMethod("usesProxy", String.class, int.class);
        services.setAccessible(true);
        bypass.setAccessible(true);
        uses.setAccessible(true);

        final int port = args.length > 0 ? Integer.parseInt(args[0]) : 1;
        @SuppressWarnings("unchecked")
        final List<String> list = (List<String>) services.invoke(null);
        System.out.println("services: " + list);
        for (String s : list) {
            System.out.println("  " + s + " | usesProxy(" + port + ")=" + uses.invoke(null, s, port)
                    + " | bypass=" + bypass.invoke(null, s));
        }
    }
}
