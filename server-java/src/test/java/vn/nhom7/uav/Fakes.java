package vn.nhom7.uav;

import java.io.IOException;
import java.time.Clock;
import java.time.Instant;
import java.time.ZoneId;
import java.time.ZoneOffset;
import java.util.List;
import java.util.concurrent.CopyOnWriteArrayList;
import java.util.concurrent.CountDownLatch;
import tools.jackson.databind.JsonNode;
import tools.jackson.databind.json.JsonMapper;
import vn.nhom7.uav.mqtt.UavLink;
import vn.nhom7.uav.ws.Peer;

/** Đồ giả dùng chung: đường nối tới UAV, một phần mềm đang mở, và đồng hồ chỉnh tay. */
public final class Fakes {
    public static final JsonMapper JSON = JsonMapper.builder().build();

    private Fakes() {}

    public record Sent(String tail, JsonNode body, int qos) {}

    public static class FakeUavLink implements UavLink {
        public volatile boolean connected = true;
        private final List<Sent> sent = new CopyOnWriteArrayList<>();

        @Override public boolean connected() {
            return connected;
        }

        @Override public void publish(String tail, Object body, int qos) {
            sent.add(new Sent(tail, JSON.valueToTree(body), qos));
        }

        public List<Sent> sent() {
            return sent;
        }

        public List<JsonNode> sent(String tail) {
            return sent.stream().filter(s -> s.tail().equals(tail)).map(Sent::body).toList();
        }
    }

    /** hang(): mọi lần gửi đứng lại cho tới release(), như trang có mạng nghẽn. */
    public static class FakePeer implements Peer {
        private final List<String> texts = new CopyOnWriteArrayList<>();
        private final List<byte[]> frames = new CopyOnWriteArrayList<>();
        private volatile CountDownLatch gate = new CountDownLatch(0);
        private volatile boolean broken;
        private volatile Integer closeCode;
        private volatile int pings;

        public FakePeer hang() {
            gate = new CountDownLatch(1);
            return this;
        }

        public void release() {
            gate.countDown();
        }

        public FakePeer broken() {
            broken = true;
            return this;
        }

        private void send() throws IOException {
            if (broken) {
                throw new IOException("đứt mạng");
            }
            try {
                gate.await();
            } catch (InterruptedException e) {
                throw new IOException(e);
            }
        }

        @Override public void sendText(String text) throws IOException {
            send();
            texts.add(text);
        }

        @Override public void sendBytes(byte[] data) throws IOException {
            send();
            frames.add(data);
        }

        @Override public void ping() throws IOException {
            send();
            pings++;
        }

        @Override public void close(int code) {
            closeCode = code;
        }

        public Integer closeCode() {
            return closeCode;
        }

        public int pings() {
            return pings;
        }

        public List<String> texts() {
            return texts;
        }

        public List<JsonNode> texts(String type) {
            return texts.stream().map(JSON::readTree).filter(t -> t.get("type").asString().equals(type))
                    .map(t -> t.get("data")).toList();
        }

        public List<byte[]> frames() {
            return frames;
        }
    }

    /** Bắt đầu lúc 1000 giây Unix, giống các bài thử của máy chủ Python. */
    public static class MutableClock extends Clock {
        private volatile Instant now = Instant.ofEpochSecond(1000);

        public void advance(double seconds) {
            now = now.plusMillis(Math.round(seconds * 1000));
        }

        public void set(double seconds) {
            now = Instant.ofEpochMilli(Math.round(seconds * 1000));
        }

        @Override public Instant instant() {
            return now;
        }

        @Override public ZoneId getZone() {
            return ZoneOffset.UTC;
        }

        @Override public Clock withZone(ZoneId zone) {
            return this;
        }
    }
}
