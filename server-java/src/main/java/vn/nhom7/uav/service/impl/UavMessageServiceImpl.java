package vn.nhom7.uav.service.impl;

import java.time.Clock;
import java.util.Map;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.stereotype.Service;
import tools.jackson.databind.JsonNode;
import tools.jackson.databind.json.JsonMapper;
import tools.jackson.databind.node.ObjectNode;
import vn.nhom7.uav.Times;
import vn.nhom7.uav.schedule.Beat;
import vn.nhom7.uav.service.AlertService;
import vn.nhom7.uav.service.CommandService;
import vn.nhom7.uav.service.FlightService;
import vn.nhom7.uav.service.UavMessageService;
import vn.nhom7.uav.ws.Broadcaster;

@Service
public class UavMessageServiceImpl implements UavMessageService, Beat {
    private static final Logger log = LoggerFactory.getLogger(UavMessageServiceImpl.class);

    private final UavStateServiceImpl live;
    private final CommandService commands;
    private final FlightService flights;
    private final AlertService alerts;
    private final Broadcaster broadcaster;
    private final JsonMapper json;
    private final Clock clock;

    public UavMessageServiceImpl(UavStateServiceImpl live, CommandService commands, FlightService flights, AlertService alerts,
                                 Broadcaster broadcaster, JsonMapper json, Clock clock) {
        this.live = live;
        this.commands = commands;
        this.flights = flights;
        this.alerts = alerts;
        this.broadcaster = broadcaster;
        this.json = json;
        this.clock = clock;
    }

    @Override
    public void handle(String topic, byte[] payload) {
        try {
            JsonNode message = json.readTree(payload);
            live.locked(() -> {
                switch (topic.substring(topic.lastIndexOf('/') + 1)) {
                    case "telemetry" -> onTelemetry((ObjectNode) message);
                    case "event" -> alerts.onEvent(message);
                    case "status" -> onStatus(message);
                    case "ack" -> commands.onAck(message);
                    default -> { }
                }
            });
        } catch (RuntimeException e) {
            log.warn("Bỏ qua bản tin ở {}: {}", topic, e.toString());
        }
    }

    private void onTelemetry(ObjectNode d) {
        double now = Times.now(clock);
        d.put("ts", now).put("lat", number(d, "lat")).put("lon", number(d, "lon")).put("alt", number(d, "alt"))
                .put("state", d.required("state").asString());
        JsonNode ms = d.remove("ms");
        live.uavMs = ms == null ? null : ms.longValue();
        live.state = d;
        live.lastSeen = now;
        live.declared = true;
        flights.record(d);
        commands.forgetLostMission(d);
        announceStatus();
        broadcaster.broadcast("telemetry", d);
    }

    private void onStatus(JsonNode d) {
        live.declared = d.required("online").asBoolean();
        announceStatus();
    }

    private void announceStatus() {
        if (live.online() != live.announced) {
            live.announced = live.online();
            broadcaster.broadcast("status", Map.of("online", live.announced));
        }
    }

    /** Xem UAV còn liên lạc không. */
    @Override
    public void beat() {
        live.locked(this::announceStatus);
    }

    static double number(JsonNode d, String field) {
        double value = d.required(field).doubleValue();
        if (!Double.isFinite(value)) {
            throw new IllegalArgumentException(field + " không phải là số");
        }
        return value;
    }
}
