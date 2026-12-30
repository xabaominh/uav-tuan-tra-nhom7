package vn.nhom7.uav.service;

/** Các bản tin UAV gửi lên qua MQTT. */
public interface UavMessageService {
    /** Không để ngoại lệ nào lọt ra: Paho sẽ cắt kết nối broker. */
    void handle(String topic, byte[] payload);
}
