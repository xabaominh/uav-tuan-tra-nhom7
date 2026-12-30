package vn.nhom7.uav.controller;

import jakarta.validation.Valid;
import jakarta.validation.constraints.DecimalMax;
import jakarta.validation.constraints.DecimalMin;
import jakarta.validation.constraints.NotNull;
import jakarta.validation.constraints.Size;
import java.util.List;
import java.util.Map;
import org.springframework.web.bind.annotation.DeleteMapping;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;
import vn.nhom7.uav.entity.Mission;
import vn.nhom7.uav.entity.Point;
import vn.nhom7.uav.service.MissionService;

@RestController
@RequestMapping("/api/missions")
class MissionController {
    record PointBody(@NotNull @DecimalMin("-90") @DecimalMax("90") Double lat,
                     @NotNull @DecimalMin("-180") @DecimalMax("180") Double lon) {}

    /** UAV chỉ nhận tối đa 16 điểm và độ cao từ 3 đến 50 m. */
    record MissionBody(@NotNull @Size(min = 1, max = 80) String name,
                       @DecimalMin("3") @DecimalMax("50") Double alt,
                       @NotNull @Size(min = 1, max = 16) List<@NotNull @Valid PointBody> points) {}

    private final MissionService missions;

    MissionController(MissionService missions) {
        this.missions = missions;
    }

    @GetMapping
    List<Mission> list() {
        return missions.list();
    }

    @PostMapping
    Map<String, Long> create(@Valid @RequestBody MissionBody body) {
        List<Point> points = body.points().stream()
                .map(p -> new Point(p.lat(), p.lon())).toList();
        return Map.of("id", missions.create(body.name(), body.alt() == null ? 10 : body.alt(), points));
    }

    @DeleteMapping("/{id}")
    Map<String, Boolean> delete(@PathVariable long id) {
        missions.delete(id);
        return Map.of("ok", true);
    }
}
