package vn.nhom7.uav.mqtt;

import java.security.SecureRandom;
import java.time.Duration;
import java.util.Arrays;
import java.util.HexFormat;
import java.util.function.BiConsumer;
import org.eclipse.paho.client.mqttv3.IMqttDeliveryToken;
import org.eclipse.paho.client.mqttv3.MqttAsyncClient;
import org.eclipse.paho.client.mqttv3.MqttCallbackExtended;
import org.eclipse.paho.client.mqttv3.MqttConnectOptions;
import org.eclipse.paho.client.mqttv3.MqttException;
import org.eclipse.paho.client.mqttv3.MqttMessage;
import org.eclipse.paho.client.mqttv3.persist.MemoryPersistence;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.stereotype.Component;
import tools.jackson.databind.json.JsonMapper;
import vn.nhom7.uav.Settings;

@Component
public class PahoUavLink implements UavLink, MqttCallbackExtended, AutoCloseable {
    private static final Logger log = LoggerFactory.getLogger(PahoUavLink.class);
    private static final String[] TAILS = {"telemetry", "event", "status", "ack"};
    private static final Duration RETRY = Duration.ofSeconds(3);

    private final Settings settings;
    private final JsonMapper json;
    private final MqttAsyncClient client;
    private final Thread firstConnect = Thread.ofVirtual().name("mqtt-noi-lan-dau").unstarted(this::connectUntilDone);
    private volatile BiConsumer<String, byte[]> onMessage;

    public PahoUavLink(Settings settings, JsonMapper json) throws MqttException {
        this.settings = settings;
        this.json = json;
        byte[] id = new byte[4];
        new SecureRandom().nextBytes(id);
        client = new MqttAsyncClient((settings.mqttTls() ? "ssl://" : "tcp://") + settings.mqttHost() + ":" + settings.mqttPort(),
                "server-" + HexFormat.of().formatHex(id), new MemoryPersistence());
        client.setCallback(this);
    }

    public void start(BiConsumer<String, byte[]> onMessage) {
        this.onMessage = onMessage;
        firstConnect.start();
    }

    /** Paho chỉ tự nối lại sau khi đã nối được một lần, nên lần đầu phải tự thử cho tới khi được. */
    private void connectUntilDone() {
        MqttConnectOptions options = new MqttConnectOptions();
        options.setCleanSession(true);
        options.setKeepAliveInterval(30);
        options.setAutomaticReconnect(true);
        options.setMaxReconnectDelay(10_000);
        options.setMaxInflight(100);
        if (!settings.mqttUser().isEmpty()) {
            options.setUserName(settings.mqttUser());
            options.setPassword(settings.mqttPass().toCharArray());
        }
        boolean told = false;
        while (true) {
            try {
                client.connect(options).waitForCompletion();
                return;
            } catch (MqttException e) {
                if (!told) {
                    log.warn("Chưa nối được broker {}, sẽ thử lại: {}", client.getServerURI(), e.toString());
                    told = true;
                }
            }
            try {
                Thread.sleep(RETRY);
            } catch (InterruptedException e) {
                return;         // máy chủ đang tắt
            }
        }
    }

    @Override
    public boolean connected() {
        return client.isConnected();
    }

    @Override
    public void publish(String tail, Object body, int qos) {
        try {
            client.publish(topic(tail), json.writeValueAsBytes(body), qos, false);
        } catch (MqttException e) {
            log.warn("Không gửi được {} xuống UAV: {}", tail, e.toString());
        }
    }

    private String topic(String tail) {
        return "uav/" + settings.uavId() + "/" + tail;
    }

    /** Đăng ký ở đây để lần nối lại nào cũng đăng ký lại, vì broker không nhớ phiên cũ. */
    @Override
    public void connectComplete(boolean reconnect, String uri) {
        log.info("{} broker {}", reconnect ? "Đã nối lại" : "Đã nối", uri);
        int[] qos = new int[TAILS.length];
        Arrays.fill(qos, 1);
        try {
            client.subscribe(Arrays.stream(TAILS).map(this::topic).toArray(String[]::new), qos);
        } catch (MqttException e) {
            log.warn("Không đăng ký được các chủ đề của UAV: {}", e.toString());
        }
    }

    @Override
    public void connectionLost(Throwable cause) {
        log.warn("Mất kết nối broker, đang tự nối lại: {}", String.valueOf(cause));
    }

    @Override
    public void messageArrived(String topic, MqttMessage message) {
        onMessage.accept(topic, message.getPayload());
    }

    @Override
    public void deliveryComplete(IMqttDeliveryToken token) {
        // UAV tự trả lời bằng bản tin ack
    }

    @Override
    public void close() {
        firstConnect.interrupt();
        try {
            client.close(true);
        } catch (MqttException e) {
            log.debug("Tắt trong lúc đang nối broker", e);
        }
    }
}
