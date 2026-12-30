package vn.nhom7.uav.entity;

import com.fasterxml.jackson.annotation.JsonIgnore;
import com.fasterxml.jackson.annotation.JsonProperty;

/** picture là tên tệp trong thư mục ảnh. Phần mềm chỉ biết có ảnh hay không, qua trường snapshot. */
public record Alert(long id, String uav, double ts, String kind, String level, double lat, double lon, String message,
                    boolean acked, String source, @JsonIgnore String picture) {
    @JsonProperty("snapshot")
    public boolean hasPicture() {
        return picture != null;
    }

    public Alert handled() {
        return new Alert(id, uav, ts, kind, level, lat, lon, message, true, source, picture);
    }

    public Alert seenBy(String source, String picture) {
        return new Alert(id, uav, ts, kind, level, lat, lon, message, acked, source, picture);
    }
}
