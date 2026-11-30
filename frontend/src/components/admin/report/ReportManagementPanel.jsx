import React, { useState, useEffect, useRef, useMemo } from 'react';
import {
  FileText,
  Search,
  RefreshCw,
  Eye,
  Trash2,
  CheckCircle,
  AlertCircle,
  AlertTriangle,
  ArrowLeft,
  Users,
  School,
  BookOpen,
  Clock,
  UserCheck,
  X,
  ChevronRight,
} from 'lucide-react';
import ConfirmModal from '../../common/ConfirmModal';
import { getAuthHeaders } from '../../../utils/AuthSession';

const formatDateVN = (dateStr) => {
  if (!dateStr) return '';
  const parts = String(dateStr).split('-');
  if (parts.length === 3) {
    return `${parts[2]}/${parts[1]}/${parts[0]}`;
  }
  return dateStr;
};

const CACHE_KEY = 'app_reports_v2_cache';

// Bản lần tải trước trong phiên trình duyệt: hiện ngay, rồi tải ngầm bản mới
const readCache = () => {
  try {
    return JSON.parse(sessionStorage.getItem(CACHE_KEY));
  } catch {
    return null;
  }
};

const toStats = (raw, classCount) => ({
  total_reports: raw.total_reports ?? raw.total ?? 0,
  total_classes: raw.total_classes ?? classCount,
  classes_with_reports: raw.classes_with_reports ?? 0,
  students_with_reports: raw.students_with_reports ?? 0,
  most_reported_classes: Array.isArray(raw.most_reported_classes) ? raw.most_reported_classes : [],
});

export default function ReportManagementPanel() {
  const [cached] = useState(readCache);
  const [classesData, setClassesData] = useState(Array.isArray(cached?.classes) ? cached.classes : []);
  const [stats, setStats] = useState(() => toStats(cached?.stats || {}, cached?.classes?.length || 0));
  const [loading, setLoading] = useState(!cached); // có bản cũ thì không che bảng khi tải ngầm
  // Làm mới, sau khi xóa: effect bên dưới tải lại; force bỏ qua cache 30 giây của máy chủ
  const [reload, setReload] = useState({ key: 0, force: false });

  // Điều hướng 2 cấp: Danh sách lớp -> Danh sách học sinh trong lớp
  const [selectedClassId, setSelectedClassId] = useState(null);
  const [selectedStudent, setSelectedStudent] = useState(null);

  // Bộ lọc cấp lớp
  const [classSearch, setClassSearch] = useState('');
  const [gradeFilter, setGradeFilter] = useState('');

  // Bộ lọc cấp học sinh
  const [studentSearch, setStudentSearch] = useState('');
  const [onlyWithReports, setOnlyWithReports] = useState(false);

  const [notification, setNotification] = useState(null);
  const [confirmDelete, setConfirmDelete] = useState(null);
  const tableTopRef = useRef(null);

  useEffect(() => {
    let ignore = false; // phản hồi của lần tải cũ không ghi đè lần mới
    (async () => {
      try {
        const url = reload.force ? '/api/v1/reports?refresh=1' : '/api/v1/reports';
        const response = await fetch(url, { headers: await getAuthHeaders() });
        const result = await response.json();
        if (ignore || !result.success) return;
        const nextClasses = Array.isArray(result.classes) ? result.classes : [];
        const nextStats = result.stats || {};
        setClassesData(nextClasses);
        setStats(toStats(nextStats, nextClasses.length));
        sessionStorage.setItem(CACHE_KEY, JSON.stringify({ classes: nextClasses, stats: nextStats }));

        // Nếu đang mở modal học sinh, đồng bộ lại dữ liệu mới nhất
        setSelectedStudent((current) => {
          if (!current) return current;
          for (const cls of nextClasses) {
            const found = (cls.students || []).find((st) => st.student_id === current.student_id);
            if (found) return { ...found, class_name: cls.class_name };
          }
          return current;
        });
      } catch (error) {
        console.error('Lỗi tải dữ liệu báo cáo:', error);
      } finally {
        if (!ignore) setLoading(false);
      }
    })();
    return () => {
      ignore = true;
    };
  }, [reload]);

  const fetchReports = (isBackground = false, forceRefresh = false) => {
    if (!isBackground || classesData.length === 0) {
      setLoading(true);
    }
    setReload((prev) => ({ key: prev.key + 1, force: forceRefresh }));
  };

  const showNotify = (message, type = 'success') => {
    setNotification({ message, type });
    setTimeout(() => setNotification(null), 3000);
  };

  const executeDeleteReport = async () => {
    if (!confirmDelete) return;
    const { studentId, reportId } = confirmDelete;
    try {
      const res = await fetch(`/api/v1/students/${studentId}/reports/${reportId}`, {
        method: 'DELETE',
        headers: await getAuthHeaders(),
      });
      const result = await res.json();
      if (result.success) {
        showNotify('Đã xóa nhận xét học sinh thành công!');
        sessionStorage.removeItem(CACHE_KEY);
        fetchReports(false, true);
      } else {
        showNotify(result.error || 'Xóa nhận xét thất bại', 'error');
      }
    } catch {
      showNotify('Lỗi kết nối máy chủ', 'error');
    } finally {
      setConfirmDelete(null);
    }
  };

  const selectedClass = useMemo(() => {
    if (selectedClassId === null) return null;
    return (
      classesData.find((c) => (c.class_id || '__unassigned__') === selectedClassId) || null
    );
  }, [classesData, selectedClassId]);

  const filteredClasses = useMemo(() => {
    const kw = classSearch.trim().toLowerCase();
    return classesData.filter((cls) => {
      const matchesSearch =
        !kw ||
        (cls.class_name && cls.class_name.toLowerCase().includes(kw)) ||
        (cls.teacher_name && cls.teacher_name.toLowerCase().includes(kw));
      const matchesGrade =
        !gradeFilter ||
        (cls.class_name && String(cls.class_name).startsWith(gradeFilter));
      return matchesSearch && matchesGrade;
    });
  }, [classesData, classSearch, gradeFilter]);

  const filteredStudents = useMemo(() => {
    if (!selectedClass) return [];
    const kw = studentSearch.trim().toLowerCase();
    return (selectedClass.students || []).filter((st) => {
      const matchesSearch = !kw || (st.full_name && st.full_name.toLowerCase().includes(kw));
      const matchesHasReports = !onlyWithReports || st.report_count > 0;
      return matchesSearch && matchesHasReports;
    });
  }, [selectedClass, studentSearch, onlyWithReports]);

  const handleOpenClass = (cls) => {
    setSelectedClassId(cls.class_id || '__unassigned__');
    setStudentSearch('');
    setOnlyWithReports(false);
    if (tableTopRef.current) {
      tableTopRef.current.scrollIntoView({ behavior: 'smooth', block: 'start' });
    }
  };

  const handleBackToClasses = () => {
    setSelectedClassId(null);
    setStudentSearch('');
    setOnlyWithReports(false);
  };

  const topWarningClasses = stats.most_reported_classes || [];

  return (
    <div className="report-management-page">
      {notification && (
        <div
          className={`fixed top-5 right-5 z-50 px-4 py-3 rounded-lg shadow-lg flex items-center gap-2 text-white ${
            notification.type === 'error' ? 'bg-red-600' : 'bg-green-600'
          }`}
          style={{ zIndex: 9999 }}
        >
          {notification.type === 'error' ? <AlertCircle size={20} /> : <CheckCircle size={20} />}
          <span>{notification.message}</span>
        </div>
      )}

      {/* Tổng quan Nhận xét học sinh */}
      <div className="student-stats-section">
        <h2>Tổng quan Nhận xét học sinh</h2>
        <div className="student-stats-grid">
          <div className="student-stat-card blue">
            <div className="student-stat-icon">
              <FileText size={22} />
            </div>
            <div className="student-stat-info">
              <span>Tổng nhận xét học sinh</span>
              <strong>{stats.total_reports}</strong>
            </div>
          </div>

          <div className="student-stat-card orange">
            <div className="student-stat-icon">
              <School size={22} />
            </div>
            <div className="student-stat-info">
              <span>Lớp có báo cáo</span>
              <strong>
                {stats.classes_with_reports} / {stats.total_classes}
              </strong>
            </div>
          </div>

          <div className="student-stat-card green">
            <div className="student-stat-icon">
              <Users size={22} />
            </div>
            <div className="student-stat-info">
              <span>Học sinh có báo cáo</span>
              <strong>{stats.students_with_reports}</strong>
            </div>
          </div>
        </div>

        {/* Ghi chú cảnh báo lớp nhận nhiều báo cáo nhất */}
        {topWarningClasses.length > 0 ? (
          <div className="report-warning-banner">
            <div className="report-warning-left">
              <div className="report-warning-icon">
                <AlertTriangle size={20} />
              </div>
              <div>
                <strong>Cảnh báo lớp nhận nhiều báo cáo nhất:</strong>{' '}
                <span>
                  {topWarningClasses.map((item, idx) => (
                    <React.Fragment key={item.class_id || item.class_name}>
                      {idx > 0 && ', '}
                      <b>Lớp {item.class_name}</b> ({item.report_count} báo cáo /{' '}
                      {item.students_with_reports} học sinh)
                    </React.Fragment>
                  ))}
                  . Ban quản trị nên kiểm tra chi tiết để kịp thời theo dõi.
                </span>
              </div>
            </div>
            {topWarningClasses.length === 1 && (
              <button
                type="button"
                className="report-warning-action"
                onClick={() => {
                  const target = classesData.find(
                    (c) => c.class_id === topWarningClasses[0].class_id
                  );
                  if (target) handleOpenClass(target);
                }}
              >
                Xem lớp {topWarningClasses[0].class_name}
                <ChevronRight size={15} />
              </button>
            )}
          </div>
        ) : (
          <div className="report-calm-banner">
            <CheckCircle size={18} />
            <span>
              Hiện chưa có lớp nào có cảnh báo về số lượng báo cáo học sinh.
            </span>
          </div>
        )}
      </div>

      {/* Panel chính: Cấp 1 (Theo lớp) hoặc Cấp 2 (Theo học sinh trong lớp) */}
      <div className="student-panel" ref={tableTopRef}>
        {!selectedClass ? (
          <>
            <div className="student-panel-heading">
              <div>
                <h2>Nhận xét học sinh theo lớp</h2>
                <p>Nhấn vào từng lớp để xem danh sách học sinh và chi tiết báo cáo</p>
              </div>
              <button
                type="button"
                className="refresh-button"
                onClick={() => {
                  sessionStorage.removeItem('app_reports_v2_cache');
                  fetchReports(false, true);
                }}
              >
                <RefreshCw size={15} /> Làm mới
              </button>
            </div>

            <div
              className="student-filters"
              style={{ display: 'flex', gap: '12px', flexWrap: 'wrap', alignItems: 'center' }}
            >
              <div style={{ flex: 1, minWidth: '240px', position: 'relative' }}>
                <input
                  type="text"
                  placeholder="Tìm kiếm theo tên lớp hoặc giáo viên chủ nhiệm..."
                  value={classSearch}
                  onChange={(e) => setClassSearch(e.target.value)}
                  style={{
                    width: '100%',
                    height: '40px',
                    padding: '0 40px 0 14px',
                    borderRadius: '10px',
                    border: '1px solid #dfe7f2',
                    backgroundColor: '#fff',
                    fontSize: '13px',
                    outline: 'none',
                    boxSizing: 'border-box',
                  }}
                />
                <span
                  style={{
                    position: 'absolute',
                    right: '14px',
                    top: '50%',
                    transform: 'translateY(-50%)',
                    color: '#94a3b8',
                    display: 'flex',
                    pointerEvents: 'none',
                  }}
                >
                  <Search size={16} />
                </span>
              </div>

              <div style={{ minWidth: '150px' }}>
                <select
                  value={gradeFilter}
                  onChange={(e) => setGradeFilter(e.target.value)}
                  style={{
                    width: '100%',
                    height: '40px',
                    padding: '0 12px',
                    borderRadius: '10px',
                    border: '1px solid #dfe7f2',
                    backgroundColor: '#fff',
                    fontSize: '13px',
                    color: '#172033',
                    outline: 'none',
                    cursor: 'pointer',
                  }}
                >
                  <option value="">Tất cả khối</option>
                  <option value="10">Khối 10</option>
                  <option value="11">Khối 11</option>
                  <option value="12">Khối 12</option>
                </select>
              </div>
            </div>

            <div className="student-table-wrap">
              <table className="student-table">
                <thead>
                  <tr>
                    <th style={{ width: '60px', textAlign: 'center' }}>STT</th>
                    <th>Lớp học</th>
                    <th>Giáo viên chủ nhiệm</th>
                    <th style={{ textAlign: 'center' }}>Sĩ số</th>
                    <th style={{ textAlign: 'center' }}>HS có báo cáo</th>
                    <th style={{ textAlign: 'center' }}>Tổng báo cáo</th>
                    <th style={{ textAlign: 'center' }}>Mức độ</th>
                    <th style={{ textAlign: 'center', width: '165px', whiteSpace: 'nowrap' }}>Thao tác</th>
                  </tr>
                </thead>
                <tbody>
                  {loading && classesData.length === 0 ? (
                    <tr>
                      <td colSpan="8" style={{ textAlign: 'center', padding: '40px', color: '#64748b' }}>
                        Đang tải dữ liệu báo cáo theo lớp...
                      </td>
                    </tr>
                  ) : filteredClasses.length === 0 ? (
                    <tr>
                      <td colSpan="8" style={{ textAlign: 'center', padding: '40px', color: '#64748b' }}>
                        Không tìm thấy lớp học nào phù hợp.
                      </td>
                    </tr>
                  ) : (
                    filteredClasses.map((cls, idx) => (
                      <tr
                        key={cls.class_id || cls.class_name || idx}
                        className="report-clickable-row"
                        onClick={() => handleOpenClass(cls)}
                      >
                        <td style={{ textAlign: 'center', fontWeight: 600, color: '#64748b' }}>
                          {idx + 1}
                        </td>
                        <td>
                          <strong style={{ color: '#1d4ed8', fontSize: '14px' }}>
                            {cls.class_name}
                          </strong>
                        </td>
                        <td style={{ color: '#334155', fontWeight: 500 }}>{cls.teacher_name}</td>
                        <td style={{ textAlign: 'center', fontWeight: 600, color: '#475569' }}>
                          {cls.student_count}
                        </td>
                        <td style={{ textAlign: 'center', fontWeight: 600, color: '#0f172a' }}>
                          {cls.students_with_reports}
                        </td>
                        <td style={{ textAlign: 'center' }}>
                          <span
                            className={`report-count-pill ${
                              cls.is_warning
                                ? 'danger'
                                : cls.report_count > 0
                                ? 'active'
                                : 'neutral'
                            }`}
                          >
                            {cls.report_count} báo cáo
                          </span>
                        </td>
                        <td style={{ textAlign: 'center' }}>
                          {cls.is_warning ? (
                            <span className="report-level-badge warning">
                              <AlertTriangle size={13} /> Nhiều báo cáo nhất
                            </span>
                          ) : cls.report_count > 0 ? (
                            <span className="report-level-badge normal">Có báo cáo</span>
                          ) : (
                            <span className="report-level-badge clean">Ổn định</span>
                          )}
                        </td>
                        <td
                          style={{ textAlign: 'center' }}
                          onClick={(e) => e.stopPropagation()}
                        >
                          <button
                            type="button"
                            className="report-drill-button"
                            onClick={() => handleOpenClass(cls)}
                          >
                            <Eye size={14} /> Xem học sinh
                          </button>
                        </td>
                      </tr>
                    ))
                  )}
                </tbody>
              </table>
            </div>
          </>
        ) : (
          <>
            {/* Cấp 2: Danh sách học sinh của lớp đã chọn */}
            <div className="student-panel-heading">
              <div style={{ display: 'flex', alignItems: 'center', gap: '14px', flexWrap: 'wrap' }}>
                <button
                  type="button"
                  className="secondary-button"
                  style={{ height: '36px', padding: '0 14px' }}
                  onClick={handleBackToClasses}
                >
                  <ArrowLeft size={15} /> Quay lại danh sách lớp
                </button>
                <div>
                  <h2 style={{ display: 'flex', alignItems: 'center', gap: '8px' }}>
                    Lớp {selectedClass.class_name}
                    {selectedClass.is_warning && (
                      <span className="report-level-badge warning">
                        <AlertTriangle size={13} /> Nhiều báo cáo nhất
                      </span>
                    )}
                  </h2>
                  <p>
                    GVCN: <b>{selectedClass.teacher_name}</b> • Sĩ số:{' '}
                    <b>{selectedClass.student_count}</b> • Có báo cáo:{' '}
                    <b>{selectedClass.students_with_reports}</b> học sinh ({selectedClass.report_count}{' '}
                    báo cáo). Nhấn vào từng học sinh để xem chi tiết.
                  </p>
                </div>
              </div>

              <button
                type="button"
                className="refresh-button"
                onClick={() => {
                  sessionStorage.removeItem('app_reports_v2_cache');
                  fetchReports(false, true);
                }}
              >
                <RefreshCw size={15} /> Làm mới
              </button>
            </div>

            <div
              className="student-filters"
              style={{ display: 'flex', gap: '12px', flexWrap: 'wrap', alignItems: 'center' }}
            >
              <div style={{ flex: 1, minWidth: '240px', position: 'relative' }}>
                <input
                  type="text"
                  placeholder="Tìm kiếm học sinh theo họ và tên..."
                  value={studentSearch}
                  onChange={(e) => setStudentSearch(e.target.value)}
                  style={{
                    width: '100%',
                    height: '40px',
                    padding: '0 40px 0 14px',
                    borderRadius: '10px',
                    border: '1px solid #dfe7f2',
                    backgroundColor: '#fff',
                    fontSize: '13px',
                    outline: 'none',
                    boxSizing: 'border-box',
                  }}
                />
                <span
                  style={{
                    position: 'absolute',
                    right: '14px',
                    top: '50%',
                    transform: 'translateY(-50%)',
                    color: '#94a3b8',
                    display: 'flex',
                    pointerEvents: 'none',
                  }}
                >
                  <Search size={16} />
                </span>
              </div>

              <label
                style={{
                  display: 'inline-flex',
                  alignItems: 'center',
                  gap: '8px',
                  fontSize: '13px',
                  color: '#334155',
                  fontWeight: 500,
                  cursor: 'pointer',
                  padding: '0 12px',
                  height: '40px',
                  borderRadius: '10px',
                  border: '1px solid #dfe7f2',
                  background: '#ffffff',
                }}
              >
                <input
                  type="checkbox"
                  checked={onlyWithReports}
                  onChange={(e) => setOnlyWithReports(e.target.checked)}
                />
                Chỉ hiện học sinh có báo cáo
              </label>
            </div>

            <div className="student-table-wrap">
              <table className="student-table">
                <thead>
                  <tr>
                    <th style={{ width: '60px', textAlign: 'center' }}>STT</th>
                    <th>Học sinh</th>
                    <th style={{ width: '110px' }}>Giới tính</th>
                    <th style={{ width: '140px' }}>Ngày sinh</th>
                    <th style={{ width: '160px', textAlign: 'center' }}>Số báo cáo</th>
                    <th style={{ width: '180px', textAlign: 'center' }}>Trạng thái</th>
                    <th style={{ width: '150px', textAlign: 'center' }}>Thao tác</th>
                  </tr>
                </thead>
                <tbody>
                  {filteredStudents.length === 0 ? (
                    <tr>
                      <td colSpan="7" style={{ textAlign: 'center', padding: '40px', color: '#64748b' }}>
                        Không có học sinh nào phù hợp trong lớp này.
                      </td>
                    </tr>
                  ) : (
                    filteredStudents.map((st, idx) => (
                      <tr
                        key={st.student_id || idx}
                        className="report-clickable-row"
                        onClick={() =>
                          setSelectedStudent({
                            ...st,
                            class_name: selectedClass.class_name,
                          })
                        }
                      >
                        <td style={{ textAlign: 'center', fontWeight: 600, color: '#64748b' }}>
                          {idx + 1}
                        </td>
                        <td>
                          <strong style={{ color: '#1d4ed8', fontSize: '13.5px' }}>
                            {st.full_name}
                          </strong>
                        </td>
                        <td style={{ color: '#475569' }}>{st.gender || '—'}</td>
                        <td style={{ color: '#475569' }}>
                          {st.birthday ? formatDateVN(st.birthday) : '—'}
                        </td>
                        <td style={{ textAlign: 'center' }}>
                          <span
                            className={`report-count-pill ${
                              st.report_count > 0 ? 'active' : 'neutral'
                            }`}
                          >
                            {st.report_count} báo cáo
                          </span>
                        </td>
                        <td style={{ textAlign: 'center' }}>
                          {st.report_count > 0 ? (
                            <span className="report-level-badge warning">Có báo cáo</span>
                          ) : (
                            <span className="report-level-badge clean">Chưa có báo cáo</span>
                          )}
                        </td>
                        <td
                          style={{ textAlign: 'center' }}
                          onClick={(e) => e.stopPropagation()}
                        >
                          <button
                            type="button"
                            className="report-drill-button"
                            onClick={() =>
                              setSelectedStudent({
                                ...st,
                                class_name: selectedClass.class_name,
                              })
                            }
                          >
                            <Eye size={14} /> Xem báo cáo
                          </button>
                        </td>
                      </tr>
                    ))
                  )}
                </tbody>
              </table>
            </div>
          </>
        )}
      </div>

      {/* Cấp 3: Modal Chi tiết báo cáo của từng học sinh */}
      {selectedStudent && (
        <div
          className="student-modal-overlay"
          style={{ zIndex: 9998 }}
          onClick={() => setSelectedStudent(null)}
        >
          <div
            className="student-modal-container"
            style={{ maxWidth: '640px', width: '95%' }}
            onClick={(e) => e.stopPropagation()}
          >
            <div className="student-modal-header">
              <div className="student-modal-title-wrap">
                <h3 style={{ display: 'flex', alignItems: 'center', gap: '10px', flexWrap: 'wrap' }}>
                  <span>Báo cáo học sinh: {selectedStudent.full_name}</span>
                  <span
                    className={`report-count-pill ${
                      selectedStudent.report_count > 0 ? 'active' : 'neutral'
                    }`}
                  >
                    {selectedStudent.report_count} báo cáo
                  </span>
                </h3>
                <p>Lớp {selectedStudent.class_name || 'Chưa phân lớp'}</p>
              </div>
              <button
                type="button"
                onClick={() => setSelectedStudent(null)}
                className="student-modal-close"
                title="Đóng"
              >
                <X size={18} />
              </button>
            </div>

            <div className="report-detail-body">
              {selectedStudent.reports && selectedStudent.reports.length > 0 ? (
                <div className="report-detail-list">
                  {selectedStudent.reports.map((rep, idx) => (
                    <div key={rep.id || idx} className="report-detail-card">
                      <div className="report-detail-card-top">
                        <div className="report-detail-meta">
                          <span className="report-meta-chip teacher">
                            <UserCheck size={14} />
                            <span>
                              Giáo viên: <strong>{rep.teacher_name || 'Giáo viên'}</strong>
                            </span>
                          </span>
                          <span className="report-meta-chip subject">
                            <BookOpen size={14} />
                            <span>
                              Môn: <strong>{rep.subject || '---'}</strong>
                            </span>
                          </span>
                          <span className="report-meta-chip period">
                            <Clock size={14} />
                            <span>
                              <strong>{rep.period || '—'}</strong>
                              {rep.session_date ? ` • ${formatDateVN(rep.session_date)}` : ''}
                              {rep.start_time && rep.end_time
                                ? ` (${rep.start_time} - ${rep.end_time})`
                                : ''}
                            </span>
                          </span>
                        </div>

                        {rep.id && (
                          <button
                            type="button"
                            className="report-delete-btn"
                            title="Xóa báo cáo này"
                            onClick={() =>
                              setConfirmDelete({
                                studentId: selectedStudent.student_id,
                                reportId: rep.id,
                              })
                            }
                          >
                            <Trash2 size={14} />
                          </button>
                        )}
                      </div>

                      <div className="report-detail-content">
                        <span className="report-detail-content-label">Nội dung báo cáo:</span>
                        <p>{rep.content}</p>
                      </div>
                    </div>
                  ))}
                </div>
              ) : (
                <div className="report-detail-empty">
                  <FileText size={32} color="#94a3b8" />
                  <p>Học sinh này hiện chưa có báo cáo / nhận xét nào từ giáo viên.</p>
                </div>
              )}
            </div>

            <div
              className="student-modal-actions"
              style={{ padding: '14px 24px', margin: 0, borderTop: '1px solid #edf2f7' }}
            >
              <button
                type="button"
                onClick={() => setSelectedStudent(null)}
                className="secondary-button"
              >
                Đóng
              </button>
            </div>
          </div>
        </div>
      )}

      {/* ConfirmModal xóa báo cáo */}
      {confirmDelete && (
        <ConfirmModal
          title="Xác nhận xóa báo cáo"
          message="Bạn có chắc chắn muốn xóa nội dung báo cáo / nhận xét này không?"
          confirmText="Xóa báo cáo"
          cancelText="Hủy"
          variant="danger"
          onConfirm={executeDeleteReport}
          onCancel={() => setConfirmDelete(null)}
        />
      )}
    </div>
  );
}
