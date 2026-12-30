package vn.nhom7.uav;

import org.springframework.beans.factory.SmartInitializingSingleton;
import org.springframework.stereotype.Component;
import vn.nhom7.uav.mqtt.PahoUavLink;
import vn.nhom7.uav.schedule.Heartbeat;
import vn.nhom7.uav.service.AuthService;
import vn.nhom7.uav.service.CommandService;
import vn.nhom7.uav.service.FlightService;
import vn.nhom7.uav.service.UavMessageService;

/** Các việc phải xong trước khi cổng web mở, theo đúng thứ tự. */
@Component
class Startup implements SmartInitializingSingleton {
    private final AuthService auth;
    private final FlightService flights;
    private final CommandService commands;
    private final PahoUavLink link;
    private final UavMessageService messages;
    private final Heartbeat heartbeat;

    Startup(AuthService auth, FlightService flights, CommandService commands, PahoUavLink link,
            UavMessageService messages, Heartbeat heartbeat) {
        this.auth = auth;
        this.flights = flights;
        this.commands = commands;
        this.link = link;
        this.messages = messages;
        this.heartbeat = heartbeat;
    }

    @Override
    public void afterSingletonsInstantiated() {
        auth.endSessionsOfOldPassword();
        flights.resume();
        commands.loadMission();
        link.start(messages::handle);
        heartbeat.start();
    }
}
