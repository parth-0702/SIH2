import 'dart:typed_data';

/// Converts strided Android YUV420 planes to the packed NV21 required by ML Kit.
Uint8List yuv420ToNv21(
  int width,
  int height,
  List<({Uint8List bytes, int rowStride, int pixelStride})> planes,
) {
  if (width <= 0 ||
      height <= 0 ||
      width.isOdd ||
      height.isOdd ||
      planes.length != 3) {
    throw const FormatException('Unsupported camera size or planes');
  }
  final result = Uint8List(width * height * 3 ~/ 2);
  var offset = 0;
  int read(int plane, int row, int column) {
    final data = planes[plane];
    final index = row * data.rowStride + column * data.pixelStride;
    if (index < 0 || index >= data.bytes.length) {
      throw const FormatException('Incomplete camera plane');
    }
    return data.bytes[index];
  }

  for (var y = 0; y < height; y++) {
    for (var x = 0; x < width; x++) {
      result[offset++] = read(0, y, x);
    }
  }
  for (var y = 0; y < height ~/ 2; y++) {
    for (var x = 0; x < width ~/ 2; x++) {
      result[offset++] = read(2, y, x);
      result[offset++] = read(1, y, x);
    }
  }
  return result;
}

/// Hysteresis and stable samples prevent a single noisy pose from counting.
class ChairRiseCounter {
  int count = 0, _seatedFrames = 0, _standingFrames = 0;
  bool seated = false;
  void resetTracking() {
    _seatedFrames = 0;
    _standingFrames = 0;
    seated = false;
  }

  bool observe(double? angle) {
    if (angle == null || !angle.isFinite) {
      resetTracking();
      return false;
    }
    if (angle < 105) {
      _standingFrames = 0;
      if (++_seatedFrames >= 3) seated = true;
    } else if (angle > 160) {
      _seatedFrames = 0;
      if (seated && ++_standingFrames >= 3) {
        seated = false;
        _standingFrames = 0;
        count++;
        return true;
      }
    } else {
      _seatedFrames = 0;
      _standingFrames = 0;
    }
    return false;
  }
}
