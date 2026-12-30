package vn.nhom7.uav.camera;

import com.fasterxml.jackson.annotation.JsonFormat;
import com.fasterxml.jackson.annotation.JsonPropertyOrder;

/** Khung quanh một người: góc trên trái, rộng, cao tính theo tỷ lệ ảnh (0 đến 1) và độ chắc chắn. Ra JSON là mảng 5 số. */
@JsonFormat(shape = JsonFormat.Shape.ARRAY)
@JsonPropertyOrder({"x", "y", "width", "height", "score"})
public record Box(double x, double y, double width, double height, double score) {}
