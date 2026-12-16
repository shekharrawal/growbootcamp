import java.net.*;

public class TestIP {
    public static void main(String[] args) throws Exception {
        String[] ips = {
            "192.168.0.101",
            "192.168.0.102",
            "192.168.0.103",
            "192.168.0.104"
        };

        for (String ip : ips) {
            InetAddress address = InetAddress.getByName(ip);

            NetworkInterface ni =
                NetworkInterface.getByInetAddress(address);

            System.out.println(ip + " => " +
                (ni == null ? "NOT FOUND" : ni.getName()));
        }
    }
}
