package vn.nhom7.uav.service.impl;

import java.time.Clock;
import java.util.List;
import org.springframework.stereotype.Service;
import tools.jackson.databind.JsonNode;
import tools.jackson.databind.node.ObjectNode;
import vn.nhom7.uav.Settings;
import vn.nhom7.uav.Times;
import vn.nhom7.uav.entity.Flight;
import vn.nhom7.uav.entity.Telemetry;
import vn.nhom7.uav.repository.BestEffort;
import vn.nhom7.uav.repository.FlightRepository;
import vn.nhom7.uav.repository.TelemetryRepository;
import vn.nhom7.uav.schedule.Beat;
import vn.nhom7.uav.service.FlightService;

@Service
public class FlightServiceImpl implements FlightService, Beat {
    /** Giây: máy chủ mở lại hoặc UAV có sóng lại trong khoảng này thì nối tiếp chuyến bay đang dở. */
    private static final int RESUME = 120;

    private final Settings settings;
    private final UavStateServiceImpl live;
    private final FlightRepository flights;
    private final TelemetryRepository telemetry;
    private final Clock clock;

    public FlightServiceImpl(Settings settings, UavStateServiceImpl live, FlightRepository flights,
                             TelemetryRepository telemetry, Clock clock) {
        this.settings = settings;
        this.live = live;
        this.flights = flights;
        this.telemetry = telemetry;
        this.clock = clock;
    }

    @Override
    public List<Flight> list() {
        return flights.findLatest();
    }

    @Override
    public List<Telemetry> track(long flightId) {
        return telemetry.findByFlightId(flightId);
    }

    @Override
    public void resume() {
        live.locked(() -> {
            live.flightId = flights.findOpenSince(Times.now(clock) - RESUME).orElse(null);
            flights.closeOpenExcept(live.flightId);
        });
    }

    @Override
    public void record(ObjectNode d) {
        BestEffort.write("dữ liệu bay", () -> {
            double ts = d.get("ts").doubleValue();
            String state = d.get("state").stringValue();
            closeIfLost(ts);
            if (state.equals("IDLE")) {
                if (live.flightId != null) {
                    end(ts);
                }
                return;
            }
            if (live.flightId == null) {
                if (state.equals("EMERGENCY")) {        // dừng khẩn cấp khi còn ở mặt đất, UAV chưa bay
                    return;
                }
                live.flightId = flights.insert(settings.uavId(), ts);
            }
            telemetry.insert(new Telemetry(live.flightId, ts, d.get("lat").doubleValue(), d.get("lon").doubleValue(),
                    d.get("alt").doubleValue(), optional(d, "speed"), optional(d, "battery"), optional(d, "distance"), state));
        });
    }

    private static Double optional(ObjectNode d, String field) {
        JsonNode value = d.path(field);
        return value.isNumber() ? value.doubleValue() : null;
    }

    private void end(double ts) {
        flights.updateEnded(live.flightId, ts);
        live.flightId = null;
    }

    /** UAV mất liên lạc quá lâu thì chuyến bay kết thúc ở mẫu cuối, giống lúc máy chủ khởi động lại. */
    private void closeIfLost(double now) {
        if (live.flightId == null) {
            return;
        }
        Double last = telemetry.findLastTs(live.flightId).orElse(null);
        if (last != null && now - last > RESUME) {
            end(last);
        }
    }

    @Override
    public void beat() {
        live.locked(() -> {
            BestEffort.write("lúc kết thúc chuyến bay", () -> closeIfLost(Times.now(clock)));
        });
    }
}
