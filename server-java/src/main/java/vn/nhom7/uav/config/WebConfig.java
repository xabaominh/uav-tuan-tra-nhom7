package vn.nhom7.uav.config;

import org.springframework.boot.web.servlet.FilterRegistrationBean;
import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Configuration;
import org.springframework.core.Ordered;
import org.springframework.core.io.FileSystemResource;
import org.springframework.web.cors.CorsConfiguration;
import org.springframework.web.cors.UrlBasedCorsConfigurationSource;
import org.springframework.web.filter.CorsFilter;
import org.springframework.web.servlet.config.annotation.ResourceHandlerRegistry;
import org.springframework.web.servlet.config.annotation.ViewControllerRegistry;
import org.springframework.web.servlet.config.annotation.WebMvcConfigurer;
import vn.nhom7.uav.Settings;

@Configuration
class WebConfig implements WebMvcConfigurer {
    private final Settings settings;

    WebConfig(Settings settings) {
        this.settings = settings;
    }

    /**
     * Dùng token trong header, không dùng cookie, nên cho phép mọi nguồn gọi API.
     * Phải là bộ lọc đứng đầu: yêu cầu OPTIONS không mang token nên không được đi tới chỗ kiểm tra đăng nhập.
     */
    @Bean
    FilterRegistrationBean<CorsFilter> cors() {
        CorsConfiguration all = new CorsConfiguration();
        all.addAllowedOrigin("*");
        all.addAllowedMethod("*");
        all.addAllowedHeader("*");
        UrlBasedCorsConfigurationSource everywhere = new UrlBasedCorsConfigurationSource();
        everywhere.registerCorsConfiguration("/**", all);
        FilterRegistrationBean<CorsFilter> filter = new FilterRegistrationBean<>(new CorsFilter(everywhere));
        filter.setOrder(Ordered.HIGHEST_PRECEDENCE);
        return filter;
    }

    /** Website đã build nằm ở web/dist, máy chủ phục vụ luôn tại địa chỉ gốc. */
    @Override
    public void addResourceHandlers(ResourceHandlerRegistry registry) {
        registry.addResourceHandler("/**").addResourceLocations(new FileSystemResource(settings.webDist() + "/"));
    }

    @Override
    public void addViewControllers(ViewControllerRegistry registry) {
        registry.addViewController("/").setViewName("forward:/index.html");
    }
}
