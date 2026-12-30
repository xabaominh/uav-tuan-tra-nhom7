package vn.nhom7.uav.controller;

import java.util.List;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.RequestParam;
import org.springframework.web.bind.annotation.RestController;
import vn.nhom7.uav.entity.CommandLog;
import vn.nhom7.uav.service.CommandService;

/** Nhật ký lệnh. Gửi lệnh thì ở {@link UavController}. */
@RestController
class CommandController {
    private final CommandService commands;

    CommandController(CommandService commands) {
        this.commands = commands;
    }

    @GetMapping("/api/commands")
    List<CommandLog> log(@RequestParam(defaultValue = "50") int limit) {
        return commands.log(limit);
    }
}
