package vn.nhom7.uav.ws;

import java.io.IOException;

/** Đầu bên kia của một WebSocket: một phần mềm đang mở, một nguồn camera hay một người xem camera. */
public interface Peer {
    void sendText(String text) throws IOException;

    void sendBytes(byte[] data) throws IOException;

    void ping() throws IOException;

    /** Trả về ngay, kể cả khi mạng bên kia đang nghẽn. */
    void close(int code);
}
