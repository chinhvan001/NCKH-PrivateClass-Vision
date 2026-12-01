import 'dart:math' as math;

import 'firestore_parsers.dart';

/// Một phần tử chỗ ngồi đã được chuẩn hóa từ `classes.seat_map`
/// (giữ nguyên cả ghế trống có `student_id == null` hoặc rỗng).
class ParsedSeatSlot {
  const ParsedSeatSlot({
    required this.seatId,
    required this.row,
    required this.column,
    required this.studentId,
    required this.status,
    required this.raw,
  });

  final String seatId;
  final int row;
  final int column;
  final String? studentId;
  final String status; // 'occupied' | 'empty' | 'locked'
  final Map<String, dynamic> raw;

  bool get isLocked => status == 'locked';
  bool get hasStudent => studentId != null && studentId!.isNotEmpty;
}

/// Kết quả phân tích toàn bộ `classes.seat_map` (bao gồm mọi key ghế trống).
class ParsedSeatMap {
  const ParsedSeatMap({
    required this.slots,
    required this.slotsByKey,
    required this.rows,
    required this.cols,
    required this.totalSeats,
    required this.gridItemCount,
    required this.validCellIndices,
    required this.seatKeysByIndex,
  });

  static const empty = ParsedSeatMap(
    slots: [],
    slotsByKey: {},
    rows: 0,
    cols: 0,
    totalSeats: 0,
    gridItemCount: 0,
    validCellIndices: {},
    seatKeysByIndex: {},
  );

  /// Toàn bộ các chỗ ngồi trong `seat_map` (KHÔNG lọc bỏ ghế `student_id == null`).
  final List<ParsedSeatSlot> slots;
  final Map<String, ParsedSeatSlot> slotsByKey;

  /// Số hàng & số cột được tính động hoàn toàn từ dữ liệu Firestore.
  final int rows;
  final int cols;

  /// Tổng số chỗ ngồi thật: bằng đúng `slots.length` khi `seat_map` có dữ liệu
  /// (ví dụ 64 phần tử -> 64, 65 phần tử -> 65), hoặc `rows * cols` khi chỉ mới
  /// có `row_count`/`column_count` từ Firestore.
  final int totalSeats;

  /// Số ô cần dựng cho `GridView` để bao phủ đúng các ghế có thật từ trái sang
  /// phải, từ trên xuống dưới (ví dụ 65 ghế trên 8 cột -> `gridItemCount = 65`,
  /// không sinh thêm 7 ô thừa ở cuối hàng 9).
  final int gridItemCount;

  /// Tập chỉ số ô hợp lệ (0-based: `(row - 1) * cols + (column - 1)`).
  final Set<int> validCellIndices;

  /// Ánh xạ chỉ số ô (0-based) -> key gốc trong `classes.seat_map` (vd: `"S01"`).
  final Map<int, String> seatKeysByIndex;

  bool get hasMatrix => rows > 0 && cols > 0 && gridItemCount > 0;
}

/// Bộ phân tích `classes.seat_map` dùng chung (Single Source of Truth) cho toàn bộ
/// `ClassModel`, `ClassDetailController`, `SessionDetailController`,
/// `SeatingManagerRepository`, `ClassroomService` và `ClassroomMatrixService`.
class SeatMapParser {
  const SeatMapParser._();

  static final RegExp _rcKeyPattern = RegExp(
    r'^[rR]\s*(\d+)\s*[-_,]?\s*[cC]\s*(\d+)$',
  );
  static final RegExp _pairKeyPattern = RegExp(r'^(\d+)\s*[,_-]\s*(\d+)$');
  static final RegExp _letterColKeyPattern = RegExp(r'^([A-Za-z])(\d+)$');
  static final RegExp _tokenPattern = RegExp(r'\d+|\D+');

  /// So sánh tự nhiên theo số học để `"S2"` đứng trước `"S10"`, `"S64"` trước `"S65"`.
  static int naturalCompare(String a, String b) {
    final ta = _tokenPattern.allMatches(a).map((m) => m.group(0)!).toList();
    final tb = _tokenPattern.allMatches(b).map((m) => m.group(0)!).toList();
    final len = math.min(ta.length, tb.length);
    for (var i = 0; i < len; i++) {
      final na = int.tryParse(ta[i]);
      final nb = int.tryParse(tb[i]);
      if (na != null && nb != null) {
        final cmp = na.compareTo(nb);
        if (cmp != 0) return cmp;
      } else {
        final cmp = ta[i].compareTo(tb[i]);
        if (cmp != 0) return cmp;
      }
    }
    return ta.length.compareTo(tb.length);
  }

  /// Parse toàn bộ `rawSeatMap` (kể cả ghế `student_id == null` / `""`).
  ///
  /// Quy tắc tính số hàng/cột:
  /// 1. Đọc tọa độ `row`/`column` của từng entry (hoặc từ key kiểu `r1_c1`, `R2C3`, `A1`..`H8`).
  /// 2. Với các entry thiếu tọa độ `row`/`column`:
  ///    - Xác định `cols` theo thứ tự: `explicitCols` -> `cameraCols` -> `maxExplicitCol` -> `sqrt(N).ceil()`.
  ///    - Tự động sắp xếp tuần tự **từ trái qua phải (cột tăng dần), từ trên xuống dưới (hàng tăng dần)**
  ///      vào các vị trí kế tiếp chưa bị chiếm.
  /// 3. `rows` = `max(maxSlotRow, explicitRows > 0 ? explicitRows : cameraRows)`
  ///    (nếu vẫn bằng 0 mà `N > 0` thì `(N / cols).ceil()`).
  /// 4. `totalSeats` = đúng số phần tử trong `seat_map` (vd: 64 -> 64, 65 -> 65).
  static ParsedSeatMap parse(
    dynamic rawSeatMap, {
    int explicitRows = 0,
    int explicitCols = 0,
    int cameraRows = 0,
    int cameraCols = 0,
  }) {
    final rawEntries = <_RawSeatEntry>[];
    if (rawSeatMap is Map) {
      final sortedKeys = rawSeatMap.keys.map((k) => k.toString()).toList()
        ..sort(naturalCompare);
      for (final key in sortedKeys) {
        final dynamic rawVal = rawSeatMap[key];
        final Map<String, dynamic> mapVal =
            rawVal is Map ? Map<String, dynamic>.from(rawVal) : <String, dynamic>{};
        rawEntries.add(_RawSeatEntry(key: key, data: mapVal));
      }
    }

    // Không có phần tử nào trong `seat_map`: chỉ dựng lưới nếu Firestore có khai báo kích thước.
    if (rawEntries.isEmpty) {
      final rows = explicitRows > 0 ? explicitRows : cameraRows;
      final cols = explicitCols > 0 ? explicitCols : cameraCols;
      if (rows <= 0 || cols <= 0) return ParsedSeatMap.empty;
      final count = rows * cols;
      return ParsedSeatMap(
        slots: const [],
        slotsByKey: const {},
        rows: rows,
        cols: cols,
        totalSeats: count,
        gridItemCount: count,
        validCellIndices: {for (var i = 0; i < count; i++) i},
        seatKeysByIndex: const {},
      );
    }

    // Chỉ coi key dạng `A1`, `B2` là (hàng chữ, cột số) khi có ít nhất 2 chữ cái đầu khác nhau,
    // tránh hiểu nhầm chuỗi tuần tự `S01..S64` là hàng thứ 19 (`S`).
    final distinctLetterPrefixes = <String>{};
    for (final entry in rawEntries) {
      final m = _letterColKeyPattern.firstMatch(entry.key.trim());
      if (m != null) {
        distinctLetterPrefixes.add(m.group(1)!.toUpperCase());
      }
    }
    final bool allowLetterRowKey = distinctLetterPrefixes.length >= 2;

    final int totalEntries = rawEntries.length;
    final List<int> entryRows = List<int>.filled(totalEntries, 0);
    final List<int> entryCols = List<int>.filled(totalEntries, 0);
    int explicitCoordCount = 0;
    int maxExplicitRow = 0;
    int maxExplicitCol = 0;

    for (var i = 0; i < totalEntries; i++) {
      final e = rawEntries[i];
      int r = FirestoreParsers.integer(e.data, ['row']);
      int c = FirestoreParsers.integer(e.data, ['column', 'col']);

      if (r <= 0 || c <= 0) {
        final keyCoord = _parseKeyCoordinates(
          e.key,
          allowLetterRow: allowLetterRowKey,
        );
        if (keyCoord != null) {
          if (r <= 0) r = keyCoord.$1;
          if (c <= 0) c = keyCoord.$2;
        }
      }

      if (r > 0 && c > 0) {
        entryRows[i] = r;
        entryCols[i] = c;
        explicitCoordCount++;
        if (r > maxExplicitRow) maxExplicitRow = r;
        if (c > maxExplicitCol) maxExplicitCol = c;
      }
    }

    // Xác định số cột (cols) trực tiếp từ `seat_map`:
    // - Nếu mọi phần tử đều có tọa độ rõ ràng -> dùng chính xác `maxExplicitCol`.
    // - Nếu một số phần tử đã có tọa độ rõ ràng với `maxExplicitCol > 1` -> ưu tiên `maxExplicitCol`
    //   để thêm 1 ghế mới (64 -> 65) không bị `column_count` cũ làm nhảy cột.
    // - Ngược lại -> ưu tiên `explicitCols` / `cameraCols`, cuối cùng `sqrt(N).ceil()`.
    int cols;
    if (explicitCoordCount == totalEntries && maxExplicitCol > 0) {
      cols = maxExplicitCol;
    } else if (explicitCoordCount > 0 && maxExplicitCol > 1) {
      cols = maxExplicitCol;
    } else {
      cols = explicitCols > 0
          ? explicitCols
          : (cameraCols > 0 ? cameraCols : 0);
      if (cols <= 0) {
        cols = math.sqrt(totalEntries).ceil();
      }
      if (maxExplicitCol > cols) {
        cols = maxExplicitCol;
      }
    }

    // Gán tọa độ tuần tự (trái -> phải, trên -> dưới) cho các phần tử thiếu row/column.
    final occupiedCoords = <(int, int)>{};
    for (var i = 0; i < totalEntries; i++) {
      if (entryRows[i] > 0 && entryCols[i] > 0) {
        occupiedCoords.add((entryRows[i], entryCols[i]));
      }
    }

    int cursorRow = 1;
    int cursorCol = 1;
    for (var i = 0; i < totalEntries; i++) {
      if (entryRows[i] > 0 && entryCols[i] > 0) continue;
      while (occupiedCoords.contains((cursorRow, cursorCol))) {
        cursorCol++;
        if (cursorCol > cols) {
          cursorCol = 1;
          cursorRow++;
        }
      }
      entryRows[i] = cursorRow;
      entryCols[i] = cursorCol;
      occupiedCoords.add((cursorRow, cursorCol));
      cursorCol++;
      if (cursorCol > cols) {
        cursorCol = 1;
        cursorRow++;
      }
    }

    int maxRow = 0;
    int maxCol = cols;
    for (var i = 0; i < totalEntries; i++) {
      if (entryRows[i] > maxRow) maxRow = entryRows[i];
      if (entryCols[i] > maxCol) maxCol = entryCols[i];
    }

    int rows = maxRow;
    if (rows <= 0) {
      rows = (totalEntries / maxCol).ceil();
    }

    final slots = <ParsedSeatSlot>[];
    final slotsByKey = <String, ParsedSeatSlot>{};
    final validCellIndices = <int>{};
    final seatKeysByIndex = <int, String>{};
    int maxCellIndex = -1;

    for (var i = 0; i < totalEntries; i++) {
      final e = rawEntries[i];
      final r = entryRows[i];
      final c = entryCols[i];
      final sid = FirestoreParsers.cleanId(e.data['student_id']);
      final statusRaw = FirestoreParsers.string(e.data, ['status']).toLowerCase();
      final status = statusRaw == 'locked'
          ? 'locked'
          : (sid != null ? 'occupied' : 'empty');

      final slot = ParsedSeatSlot(
        seatId: FirestoreParsers.string(e.data, ['seat_id'], e.key),
        row: r,
        column: c,
        studentId: sid,
        status: status,
        raw: e.data,
      );
      slots.add(slot);
      slotsByKey[e.key] = slot;

      final cellIndex = (r - 1) * maxCol + (c - 1);
      if (cellIndex >= 0) {
        validCellIndices.add(cellIndex);
        seatKeysByIndex.putIfAbsent(cellIndex, () => e.key);
        if (cellIndex > maxCellIndex) maxCellIndex = cellIndex;
      }
    }

    final int gridItemCount = maxCellIndex >= 0 ? (maxCellIndex + 1) : 0;

    return ParsedSeatMap(
      slots: slots,
      slotsByKey: slotsByKey,
      rows: rows,
      cols: maxCol,
      totalSeats: slots.length,
      gridItemCount: gridItemCount,
      validCellIndices: validCellIndices,
      seatKeysByIndex: seatKeysByIndex,
    );
  }

  static (int, int)? _parseKeyCoordinates(
    String key, {
    required bool allowLetterRow,
  }) {
    final trimmed = key.trim();
    final rcMatch = _rcKeyPattern.firstMatch(trimmed);
    if (rcMatch != null) {
      final r = int.tryParse(rcMatch.group(1)!) ?? 0;
      final c = int.tryParse(rcMatch.group(2)!) ?? 0;
      if (r > 0 && c > 0) return (r, c);
    }

    final pairMatch = _pairKeyPattern.firstMatch(trimmed);
    if (pairMatch != null) {
      final r = int.tryParse(pairMatch.group(1)!) ?? 0;
      final c = int.tryParse(pairMatch.group(2)!) ?? 0;
      if (r > 0 && c > 0) return (r, c);
    }

    if (allowLetterRow) {
      final letterMatch = _letterColKeyPattern.firstMatch(trimmed);
      if (letterMatch != null) {
        final rowLetter = letterMatch.group(1)!.toUpperCase().codeUnitAt(0);
        final r = rowLetter - 'A'.codeUnitAt(0) + 1;
        final c = int.tryParse(letterMatch.group(2)!) ?? 0;
        if (r > 0 && c > 0) return (r, c);
      }
    }

    return null;
  }
}

class _RawSeatEntry {
  const _RawSeatEntry({required this.key, required this.data});
  final String key;
  final Map<String, dynamic> data;
}
