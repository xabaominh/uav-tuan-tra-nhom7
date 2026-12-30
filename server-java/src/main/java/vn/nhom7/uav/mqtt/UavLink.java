package vn.nhom7.uav.mqtt;

/** Đường gửi xuống UAV. Nơi gọi chỉ biết phần cuối của chủ đề, như "command" hay "heartbeat". */
public interface UavLink {
    boolean connected();

    /** Không chờ kết quả và không ném lỗi: UAV đã nhận hay chưa thì biết qua bản tin ack. */
    void publish(String tail, Object body, int qos);
}
