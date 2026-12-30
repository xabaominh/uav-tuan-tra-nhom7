package vn.nhom7.uav;

import org.springframework.beans.factory.SmartInitializingSingleton;
import org.springframework.stereotype.Component;
import vn.nhom7.uav.auth.PasswordMark;
import vn.nhom7.uav.live.CommandService;
import vn.nhom7.uav.live.FlightRecorder;
import vn.nhom7.uav.live.Heartbeat;
import vn.nhom7.uav.live.UavMessageHandler;
import vn.nhom7.uav.mqtt.PahoUavLink;

/** Các việc phải xong trước khi cổng web mở, theo đúng thứ tự. */
@Component
class Startup implements SmartInitializingSingleton {
    private final PasswordMark passwordMark;
    private final FlightRecorder flights;
    private final CommandService commands;
    private final PahoUavLink link;
    private final UavMessageHandler messages;
    private final Heartbeat heartbeat;

    Startup(PasswordMark passwordMark, FlightRecorder flights, CommandService commands, PahoUavLink link,
            UavMessageHandler messages, Heartbeat heartbeat) {
        this.passwordMark = passwordMark;
        this.flights = flights;
        this.commands = commands;
        this.link = link;
        this.messages = messages;
        this.heartbeat = heartbeat;
    }

    @Override
    public void afterSingletonsInstantiated() {
        passwordMark.endSessionsOfOldPassword();
        flights.resume();
        commands.loadMission();
        link.start(messages::handle);
        heartbeat.start();
    }
}
