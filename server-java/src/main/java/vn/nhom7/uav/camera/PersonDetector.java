package vn.nhom7.uav.camera;

import java.io.IOException;
import java.util.List;

public interface PersonDetector {
    List<Box> find(byte[] jpeg) throws IOException;

    /** Ảnh JPEG đã vẽ khung quanh người, để lưu kèm cảnh báo. */
    byte[] draw(byte[] jpeg, List<Box> boxes) throws IOException;
}
