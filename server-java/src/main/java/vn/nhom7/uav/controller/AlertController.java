package vn.nhom7.uav.controller;

import java.util.List;
import java.util.Map;
import org.springframework.core.io.FileSystemResource;
import org.springframework.core.io.Resource;
import org.springframework.http.MediaType;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RequestParam;
import org.springframework.web.bind.annotation.RestController;
import vn.nhom7.uav.entity.Alert;
import vn.nhom7.uav.exception.ApiException;
import vn.nhom7.uav.service.AlertService;

@RestController
@RequestMapping("/api/alerts")
class AlertController {
    private final AlertService alerts;

    AlertController(AlertService alerts) {
        this.alerts = alerts;
    }

    @GetMapping
    List<Alert> list(@RequestParam(defaultValue = "50") int limit) {
        return alerts.list(limit);
    }

    @PostMapping("/{id}/ack")
    Map<String, Boolean> ack(@PathVariable long id) {
        alerts.ack(id);
        return Map.of("ok", true);
    }

    @GetMapping("/{id}/snapshot")
    ResponseEntity<Resource> snapshot(@PathVariable long id) {
        return ResponseEntity.ok().contentType(MediaType.IMAGE_JPEG).body(new FileSystemResource(
                alerts.picture(id).orElseThrow(() -> new ApiException(404, "Cảnh báo này không có ảnh"))));
    }
}
