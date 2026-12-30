package vn.nhom7.uav.api;

import java.util.List;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;
import tools.jackson.databind.node.ObjectNode;
import vn.nhom7.uav.Settings;
import vn.nhom7.uav.live.LiveState;

@RestController
@RequestMapping("/api/uavs")
class UavController {
    record Uav(String id, String name, boolean online, boolean sim) {}

    private final Settings settings;
    private final LiveState live;

    UavController(Settings settings, LiveState live) {
        this.settings = settings;
        this.live = live;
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
}
