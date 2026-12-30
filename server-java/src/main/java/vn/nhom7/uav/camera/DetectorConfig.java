package vn.nhom7.uav.camera;

import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Configuration;
import vn.nhom7.uav.Settings;

@Configuration
class DetectorConfig {
    @Bean
    PersonDetector personDetector(Settings settings) {
        return OnnxPersonDetector.tryLoad(settings.model()).orElse(null);
    }
}
