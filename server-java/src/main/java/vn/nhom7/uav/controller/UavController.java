package vn.nhom7.uav.controller;

import com.fasterxml.jackson.annotation.JsonProperty;
import jakarta.validation.Valid;
import jakarta.validation.constraints.NotNull;
import jakarta.validation.constraints.Pattern;
import java.util.List;
import java.util.Map;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestAttribute;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;
import tools.jackson.databind.node.ObjectNode;
import vn.nhom7.uav.Settings;
import vn.nhom7.uav.entity.Session;
import vn.nhom7.uav.exception.ApiException;
import vn.nhom7.uav.service.CommandService;
import vn.nhom7.uav.service.UavStateService;

@RestController
@RequestMapping("/api/uavs")
class UavController {
    record Uav(String id, String name, boolean online, boolean sim) {}

    record Command(@NotNull String type, Map<String, Double> params) {}

    record MissionRef(@NotNull @JsonProperty("mission_id") Long missionId) {}

    record Situation(@NotNull @Pattern(regexp = "person|obstacle|low_battery|wind|gps_lost|clear") String action) {}

    private final Settings settings;
    private final UavStateService live;
    private final CommandService commands;

    UavController(Settings settings, UavStateService live, CommandService commands) {
        this.settings = settings;
        this.live = live;
        this.commands = commands;
    }

    private void check(String id) {
        if (!id.equals(settings.uavId())) {
            throw new ApiException(404, "Không có UAV này");
        }
    }

    @GetMapping
    List<Uav> list() {
        return List.of(new Uav(settings.uavId(), settings.uavName(), live.online(), settings.sim()));
    }

    @GetMapping("/{id}/state")
    ObjectNode state(@PathVariable String id) {
        check(id);
        return live.view();
    }

    @PostMapping("/{id}/command")
    Map<String, String> command(@PathVariable String id, @Valid @RequestBody Command body, @RequestAttribute Session session) {
        check(id);
        return Map.of("cmd_id", commands.command(body.type(), body.params() == null ? Map.of() : body.params(), session));
    }

    @PostMapping("/{id}/mission")
    Map<String, Object> assignMission(@PathVariable String id, @Valid @RequestBody MissionRef body, @RequestAttribute Session session) {
        check(id);
        return Map.of("ok", true, "cmd_id", commands.assignMission(body.missionId(), session));
    }

    @PostMapping("/{id}/sim")
    Map<String, Boolean> simulate(@PathVariable String id, @Valid @RequestBody Situation body) {
        check(id);
        commands.simulate(body.action());
        return Map.of("ok", true);
    }
}
