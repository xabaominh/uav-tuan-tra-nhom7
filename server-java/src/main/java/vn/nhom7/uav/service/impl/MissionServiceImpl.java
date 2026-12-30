package vn.nhom7.uav.service.impl;

import java.time.Clock;
import java.util.List;
import org.springframework.stereotype.Service;
import vn.nhom7.uav.Times;
import vn.nhom7.uav.entity.Mission;
import vn.nhom7.uav.entity.Point;
import vn.nhom7.uav.repository.MissionRepository;
import vn.nhom7.uav.service.MissionService;

@Service
public class MissionServiceImpl implements MissionService {
    private final MissionRepository missions;
    private final Clock clock;

    public MissionServiceImpl(MissionRepository missions, Clock clock) {
        this.missions = missions;
        this.clock = clock;
    }

    @Override
    public List<Mission> list() {
        return missions.findAll();
    }

    @Override
    public long create(String name, double alt, List<Point> points) {
        return missions.insert(name, alt, points, Times.now(clock));
    }

    @Override
    public void delete(long id) {
        missions.deleteById(id);
    }
}
