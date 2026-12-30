package vn.nhom7.uav;

import java.time.Clock;
import org.springframework.boot.SpringApplication;
import org.springframework.boot.autoconfigure.SpringBootApplication;
import org.springframework.boot.jdbc.autoconfigure.DataSourceAutoConfiguration;
import org.springframework.context.annotation.Bean;
import org.springframework.context.support.GenericApplicationContext;

/**
 * Máy chủ UAV tuần tra: REST và WebSocket cho website, app, desktop; MQTT với UAV; SQLite để lưu trữ.
 * Mô tả API: xem API-APP.md. Cơ sở dữ liệu do {@link vn.nhom7.uav.repository.Database} tự mở.
 */
@SpringBootApplication(exclude = DataSourceAutoConfiguration.class)
public class UavServer {
    public static void main(String[] args) {
        Settings settings;
        try {
            settings = Settings.load(Settings.home(System.getenv()), System.getenv());
        } catch (IllegalStateException e) {
            System.err.println(e.getMessage());
            System.exit(1);
            return;
        }
        SpringApplication app = new SpringApplication(UavServer.class);
        app.addInitializers(c -> ((GenericApplicationContext) c).registerBean(Settings.class, () -> settings));
        app.run(args);
    }

    @Bean
    Clock clock() {
        return Clock.systemUTC();
    }
}
