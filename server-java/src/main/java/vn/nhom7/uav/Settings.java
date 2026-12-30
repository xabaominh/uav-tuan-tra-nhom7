package vn.nhom7.uav;

import java.io.IOException;
import java.io.UncheckedIOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.HashMap;
import java.util.Map;

/** Cấu hình lấy từ server/.env. Biến môi trường luôn thắng tệp, kể cả khi rỗng. */
public record Settings(
        String adminUser, String adminPass, String uavId, String uavName, Path dbPath, Path snapDir,
        boolean sim,                // UAV ảo trong mo_phong/, nhận thêm lệnh giả lập tình huống
        double offlineAfter,        // giây không có telemetry thì coi là mất kết nối
        String mqttHost, int mqttPort, boolean mqttTls, String mqttUser, String mqttPass,
        Path model, Path webDist) {

    /** Thư mục chứa .env và dữ liệu, dùng chung với máy chủ Python. */
    static Path home(Map<String, String> env) {
        String chosen = env.get("UAV_HOME");
        Path home = chosen != null ? Path.of(chosen) : Files.isDirectory(Path.of("server")) ? Path.of("server") : Path.of("../server");
        return home.toAbsolutePath().normalize();
    }

    public static Settings load(Path home, Map<String, String> env) {
        Map<String, String> v = readFile(home.resolve(".env"));
        v.putAll(env);
        String pass = v.getOrDefault("ADMIN_PASS", ""), id = v.getOrDefault("UAV_ID", ""), name = v.getOrDefault("UAV_NAME", "");
        if (pass.isEmpty() || id.isEmpty()) {
            throw new IllegalStateException("Thiếu ADMIN_PASS hoặc UAV_ID. Hãy sao chép .env.example thành .env rồi điền.");
        }
        Path db = Path.of(v.getOrDefault("DB_PATH", home.resolve("uav.db").toString())).toAbsolutePath();
        return new Settings(v.getOrDefault("ADMIN_USER", "admin"), pass, id, name.isEmpty() ? id : name,
                db, db.resolveSibling("anh-canh-bao"), "1".equals(v.get("UAV_SIM")),
                Double.parseDouble(v.getOrDefault("OFFLINE_AFTER", "10")),
                v.getOrDefault("MQTT_HOST", "localhost"), Integer.parseInt(v.getOrDefault("MQTT_PORT", "1883")),
                "1".equals(v.get("MQTT_TLS")), v.getOrDefault("MQTT_USER", ""), v.getOrDefault("MQTT_PASS", ""),
                home.resolve("mo_hinh/yolox_tiny.onnx"), home.resolveSibling("web/dist"));
    }

    private static Map<String, String> readFile(Path file) {
        Map<String, String> values = new HashMap<>();
        if (!Files.exists(file)) {
            return values;
        }
        try {
            // Notepad có thể thêm dấu BOM ở đầu tệp
            for (String line : Files.readString(file).replaceFirst("^\uFEFF", "").lines().toList()) {
                int equals = line.indexOf('=');
                if (equals >= 0 && !line.stripLeading().startsWith("#")) {
                    values.putIfAbsent(line.substring(0, equals).strip(), line.substring(equals + 1).strip());
                }
            }
        } catch (IOException e) {
            throw new UncheckedIOException(e);
        }
        return values;
    }
}
