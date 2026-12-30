package vn.nhom7.uav;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;

import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.Map;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;

class SettingsTest {
    @TempDir Path home;

    Settings load(String envFile, Map<String, String> env) throws IOException {
        Files.writeString(home.resolve(".env"), envFile);
        return Settings.load(home, env);
    }

    @Test void envFileSavedByNotepad() throws IOException {
        assertThat(load("\uFEFFADMIN_PASS=a\nUAV_ID=thu\n", Map.of()).adminPass()).isEqualTo("a");
    }

    @Test void commentsSpacesAndEqualSigns() throws IOException {
        Settings s = load("# UAV_ID=sai\r\n ADMIN_PASS = a=b \r\nUAV_ID=thu\r\n\r\nrác\r\n", Map.of());
        assertThat(s.adminPass()).isEqualTo("a=b");
        assertThat(s.uavId()).isEqualTo("thu");
    }

    @Test void environmentWinsOverFile() throws IOException {
        assertThat(load("ADMIN_PASS=a\nUAV_ID=thu\n", Map.of("ADMIN_PASS", "b")).adminPass()).isEqualTo("b");
    }

    /** chay.py truyền MQTT_USER rỗng để bỏ tài khoản broker ghi trong .env. */
    @Test void emptyVariableStillOverridesFile() throws IOException {
        assertThat(load("ADMIN_PASS=a\nUAV_ID=thu\nMQTT_USER=x\n", Map.of("MQTT_USER", "")).mqttUser()).isEmpty();
    }

    @Test void nameFallsBackToId() throws IOException {
        assertThat(load("ADMIN_PASS=a\nUAV_ID=thu\n", Map.of()).uavName()).isEqualTo("thu");
        assertThat(load("ADMIN_PASS=a\nUAV_ID=thu\nUAV_NAME=\n", Map.of()).uavName()).isEqualTo("thu");
    }

    @Test void defaultsMatchThePythonServer() throws IOException {
        Settings s = load("ADMIN_PASS=a\nUAV_ID=thu\n", Map.of());
        assertThat(s.adminUser()).isEqualTo("admin");
        assertThat(s.offlineAfter()).isEqualTo(10);
        assertThat(s.sim()).isFalse();
        assertThat(s.mqttHost()).isEqualTo("localhost");
        assertThat(s.mqttPort()).isEqualTo(1883);
        assertThat(s.mqttTls()).isFalse();
        assertThat(s.dbPath()).isEqualTo(home.resolve("uav.db"));
        assertThat(s.snapDir()).isEqualTo(home.resolve("anh-canh-bao"));
        assertThat(s.model()).isEqualTo(home.resolve("mo_hinh/yolox_tiny.onnx"));
        assertThat(s.webDist()).isEqualTo(home.resolveSibling("web/dist"));
    }

    @Test void missingPasswordStops() {
        assertThatThrownBy(() -> load("UAV_ID=thu\n", Map.of()))
                .hasMessage("Thiếu ADMIN_PASS hoặc UAV_ID. Hãy sao chép .env.example thành .env rồi điền.");
        assertThatThrownBy(() -> load("ADMIN_PASS=a\nUAV_ID=thu\n", Map.of("ADMIN_PASS", "")))
                .isInstanceOf(IllegalStateException.class);
    }
}
