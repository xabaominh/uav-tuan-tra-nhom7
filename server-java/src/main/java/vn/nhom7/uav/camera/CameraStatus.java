package vn.nhom7.uav.camera;

/** detector là máy chủ này có nhận diện được người hay không. */
public record CameraStatus(boolean on, String source, boolean detector) {}
