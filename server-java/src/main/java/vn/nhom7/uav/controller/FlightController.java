package vn.nhom7.uav.controller;

import java.util.List;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;
import vn.nhom7.uav.entity.Flight;
import vn.nhom7.uav.entity.Telemetry;
import vn.nhom7.uav.service.FlightService;

@RestController
@RequestMapping("/api/flights")
class FlightController {
    private final FlightService flights;

    FlightController(FlightService flights) {
        this.flights = flights;
    }

    @GetMapping
    List<Flight> list() {
        return flights.list();
    }

    @GetMapping("/{id}/track")
    List<Telemetry> track(@PathVariable long id) {
        return flights.track(id);
    }
}
