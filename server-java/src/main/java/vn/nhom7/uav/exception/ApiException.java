package vn.nhom7.uav.exception;

/** Lỗi trả về cho phần mềm dưới dạng {"detail": "..."}. */
public class ApiException extends RuntimeException {
    private final int status;

    public ApiException(int status, String detail) {
        super(detail);
        this.status = status;
    }

    public int status() {
        return status;
    }
}
