import { useState, useEffect, useRef, useMemo, useCallback } from 'react';
import {
  Users, UserCheck, UserX, Clock, Search, RefreshCw,
  Plus, Eye, Edit, Trash2, X, CheckCircle, AlertCircle, ChevronLeft, ChevronRight, Upload
} from 'lucide-react';
import { SkeletonTable } from '../../common/SkeletonLoader';
import ConfirmModal from '../../common/ConfirmModal';
import VietnameseDateInput from '../../common/VietnameseDateInput';

import { getAuthHeaders } from '../../../utils/AuthSession';
import ImportFileModal from '../ImportFileModal';

const CACHE_KEY = 'app_students_cache_data';
const EMPTY_STATS = { total: 0, active: 0, paused: 0, dropped: 0 };

// Bản lần tải trước trong phiên trình duyệt: hiện ngay, rồi tải ngầm bản mới
const readCache = () => {
  try {
    return JSON.parse(sessionStorage.getItem(CACHE_KEY));
  } catch {
    return null;
  }
};

export default function StudentManagementPanel() {
  const [cached] = useState(readCache);
  const [students, setStudents] = useState(cached?.data || []);
  const [classList, setClassList] = useState(cached?.classes || []);
  const [stats, setStats] = useState(cached?.stats || EMPTY_STATS);
  const [loading, setLoading] = useState(!cached); // có bản cũ thì không che bảng khi tải ngầm
  // Mỗi lần đổi là một lần tải; background: tải ngầm, lỗi không báo (như lúc mở trang)
  const [reload, setReload] = useState({ key: 0, background: true });
  const [searchTerm, setSearchTerm] = useState('');
  
  // Bộ lọc Khối, Lớp và Trạng thái
  const [selectedGradeFilter, setSelectedGradeFilter] = useState('');
  const [selectedClassFilter, setSelectedClassFilter] = useState('');
  const [selectedStatusFilter, setSelectedStatusFilter] = useState('');

  // Phân trang 50 học sinh / trang
  const [currentPage, setCurrentPage] = useState(1);
  const pageSize = 50;

  const tableTopRef = useRef(null);
  
  const [showAddModal, setShowAddModal] = useState(false);
  const [showImportModal, setShowImportModal] = useState(false);
  const [showEditModal, setShowEditModal] = useState(false);
  const [showDetailModal, setShowDetailModal] = useState(false);
  const [selectedStudent, setSelectedStudent] = useState(null);

  const [formData, setFormData] = useState({
    full_name: '',
    birthday: '',
    gender: 'Nam',
    parent_phonenumber: '',
    parent_name: '',
    parent_email: '',
    'e-mail': '',
    class_id: '',
    status: 'Đang học'
  });

  const [notification, setNotification] = useState(null);
  const [confirmModal, setConfirmModal] = useState({
    open: false,
    title: '',
    message: '',
    confirmText: 'Xác nhận xóa',
    variant: 'danger',
    onConfirm: null,
  });

  const closeConfirmModal = () =>
    setConfirmModal({
      open: false,
      title: '',
      message: '',
      confirmText: 'Xác nhận xóa',
      variant: 'danger',
      onConfirm: null,
    });

  const showNotify = useCallback((message, type = 'success') => {
    setNotification({ message, type });
    setTimeout(() => setNotification(null), 3000);
  }, []);

  // Làm mới, sau khi thêm/sửa/nhập file: effect bên dưới tải lại (lúc mở trang: tải ngầm)
  const fetchStudents = (isBackground = false) => {
    if (!isBackground || students.length === 0) {
      setLoading(true);
    }
    setReload((previous) => ({ key: previous.key + 1, background: isBackground }));
  };

  useEffect(() => {
    let ignore = false; // phản hồi của lần tải cũ không ghi đè lần mới
    (async () => {
      try {
        const response = await fetch('/api/v1/students', { headers: await getAuthHeaders() });
        const result = await response.json();
        if (!ignore && result.success) {
          setStudents(result.data);
          setStats(result.stats);
          setClassList(result.classes || []);

          sessionStorage.setItem(CACHE_KEY, JSON.stringify(result));
        }
      } catch {
        if (!ignore && !reload.background) {
          showNotify('Lỗi khi tải danh sách học sinh', 'error');
        }
      } finally {
        if (!ignore) setLoading(false);
      }
    })();
    return () => {
      ignore = true;
    };
  }, [reload, showNotify]);

  const formatDate = (birthdayField) => {
    if (!birthdayField) return '---';
    try {
      let date;
      if (typeof birthdayField === 'object' && birthdayField._seconds) {
        date = new Date(birthdayField._seconds * 1000);
      } else {
        date = new Date(birthdayField);
      }
      if (isNaN(date.getTime())) return birthdayField;
      const day = String(date.getDate()).padStart(2, '0');
      const month = String(date.getMonth() + 1).padStart(2, '0');
      const year = date.getFullYear();
      return `${day}/${month}/${year}`;
    } catch {
      return birthdayField;
    }
  };

  const getBirthdayForInput = (birthdayField) => {
    if (!birthdayField) return '';
    try {
      let date;
      if (typeof birthdayField === 'object' && birthdayField._seconds) {
        date = new Date(birthdayField._seconds * 1000);
      } else {
        date = new Date(birthdayField);
      }
      if (isNaN(date.getTime())) return '';
      const year = date.getFullYear();
      const month = String(date.getMonth() + 1).padStart(2, '0');
      const day = String(date.getDate()).padStart(2, '0');
      return `${year}-${month}-${day}`;
    } catch {
      return '';
    }
  };

  const handleCreateStudent = async (e) => {
    e.preventDefault();
    try {
      const res = await fetch('/api/v1/students', {
        method: 'POST',
        headers: await getAuthHeaders(),
        body: JSON.stringify(formData)
      });
      const result = await res.json();
      if (result.success) {
        showNotify('Thêm học sinh thành công!');
        setShowAddModal(false);
        sessionStorage.removeItem(CACHE_KEY);
        fetchStudents(false);
        setFormData({ full_name: '', birthday: '', gender: 'Nam', parent_phonenumber: '', parent_name: '', parent_email: '', 'e-mail': '', class_id: '', status: 'Đang học' });
      } else {
        showNotify(result.error || 'Thêm thất bại', 'error');
      }
    } catch {
      showNotify('Lỗi kết nối server', 'error');
    }
  };

  const handleUpdateStudent = async (e) => {
    e.preventDefault();
    if (!selectedStudent) return;
    try {
      const res = await fetch(`/api/v1/students/${selectedStudent.id}`, {
        method: 'PUT',
        headers: await getAuthHeaders(),
        body: JSON.stringify(formData)
      });
      const result = await res.json();
      if (result.success) {
        showNotify('Cập nhật thông tin học sinh thành công!');
        setShowEditModal(false);
        sessionStorage.removeItem(CACHE_KEY);
        fetchStudents(false);
      } else {
        showNotify(result.error || 'Cập nhật thất bại', 'error');
      }
    } catch {
      showNotify('Lỗi kết nối server', 'error');
    }
  };

  const handleDelete = (studentId) => {
    const targetStudent = students.find((s) => s.id === studentId);
    const studentLabel = targetStudent?.full_name ? `"${targetStudent.full_name}"` : 'này';
    setConfirmModal({
      open: true,
      title: 'Xác nhận xóa học sinh',
      message: `Bạn có chắc chắn muốn xóa / chuyển trạng thái học sinh ${studentLabel} thành thôi học không?`,
      confirmText: 'Xác nhận xóa',
      variant: 'danger',
      onConfirm: async () => {
        try {
          const res = await fetch(`/api/v1/students/${studentId}`, { method: 'DELETE', headers: await getAuthHeaders() });
          const result = await res.json();
          if (result.success) {
            showNotify('Đã cập nhật trạng thái học sinh');
            sessionStorage.removeItem(CACHE_KEY);
            fetchStudents(false);
          } else {
            showNotify(result.error || 'Xóa học sinh thất bại', 'error');
          }
        } catch {
          showNotify('Lỗi xóa học sinh', 'error');
        } finally {
          closeConfirmModal();
        }
      },
    });
  };

  const handleOpenDetail = async (student) => {
    try {
      const res = await fetch(`/api/v1/students/${student.id}`, { headers: await getAuthHeaders() });
      const result = await res.json();
      let detailData = result.success ? result.data : student;
      if (detailData.gender === 'female' || detailData.gender === 'Female') detailData.gender = 'Nữ';
      else if (detailData.gender === 'male' || detailData.gender === 'Male') detailData.gender = 'Nam';
      setSelectedStudent(detailData);
      setShowDetailModal(true);
    } catch {
      setSelectedStudent(student);
      setShowDetailModal(true);
    }
  };

  const handleDeleteReport = (reportIdx) => {
    setConfirmModal({
      open: true,
      title: 'Xác nhận xóa ghi chú',
      message: 'Bạn có chắc chắn muốn xóa ghi chú này không?',
      confirmText: 'Xác nhận xóa',
      variant: 'danger',
      onConfirm: async () => {
        const note = (selectedStudent.notes || [])[reportIdx];
        try {
          // id ghi chú: {session_id}_{seat_id} (ghi chú theo ghế của tiết) hoặc id trong students/{id}/student_note
          const res = await fetch(
            `/api/v1/students/${encodeURIComponent(selectedStudent.id)}/reports/${encodeURIComponent(note?.id || '')}`,
            { method: 'DELETE', headers: await getAuthHeaders() }
          );
          const result = await res.json();
          if (!result.success) {
            showNotify(result.error || 'Xóa ghi chú thất bại', 'error');
            return;
          }
          const updatedNotes = [...(selectedStudent.notes || [])];
          updatedNotes.splice(reportIdx, 1);
          setSelectedStudent({ ...selectedStudent, notes: updatedNotes });
          showNotify('Đã xóa ghi chú');
        } catch {
          showNotify('Lỗi kết nối máy chủ', 'error');
        } finally {
          closeConfirmModal();
        }
      },
    });
  };

  const parseFullName = (fullName) => {
    const trimmed = (fullName || "").trim();
    if (!trimmed || trimmed === "Chưa cập nhật") {
      return { firstName: "zzz", fullName: trimmed };
    }
    const parts = trimmed.split(/\s+/);
    const firstName = parts[parts.length - 1];
    return { firstName, fullName: trimmed };
  };

  const sortedAndIndexedStudents = useMemo(() => {
    const sorted = [...students].sort((a, b) => {
      const personA = parseFullName(a.full_name);
      const personB = parseFullName(b.full_name);

      const compareFirstName = personA.firstName.localeCompare(
        personB.firstName,
        'vi',
        { sensitivity: 'accent', numeric: true }
      );

      if (compareFirstName !== 0) {
        return compareFirstName;
      }

      return personA.fullName.localeCompare(
        personB.fullName,
        'vi',
        { sensitivity: 'accent', numeric: true }
      );
    });

    return sorted.map((student, index) => ({
      ...student,
      originalIndex: index + 1
    }));
  }, [students]);

  const filteredStudents = useMemo(() => {
    const keyword = searchTerm.trim().toLowerCase();

    return sortedAndIndexedStudents.filter(s => {
      const matchesSearch = 
        !keyword ||
        (s.full_name && s.full_name.toLowerCase().includes(keyword)) ||
        (s.phone_number && s.phone_number.includes(keyword)) ||
        (s.parent_phonenumber && s.parent_phonenumber.includes(keyword)) ||
        (s.parent_email && s.parent_email.toLowerCase().includes(keyword)) ||
        (s.parent_id && s.parent_id.toLowerCase().includes(keyword));
      
      const matchesClass = 
        !selectedClassFilter || 
        s.class_id === selectedClassFilter || 
        s.current_class === selectedClassFilter;

      const matchesGrade = 
        !selectedGradeFilter || 
        (s.current_class && s.current_class.startsWith(selectedGradeFilter)) ||
        (s.grade && String(s.grade) === selectedGradeFilter);

      const matchesStatus = 
        !selectedStatusFilter || 
        s.status === selectedStatusFilter;

      return matchesSearch && matchesClass && matchesGrade && matchesStatus;
    });
  }, [sortedAndIndexedStudents, searchTerm, selectedClassFilter, selectedGradeFilter, selectedStatusFilter]);

  const totalPages = Math.ceil(filteredStudents.length / pageSize) || 1;
  const safeCurrentPage = totalPages === 0 ? 1 : Math.min(currentPage, totalPages);
  const startIndex = (safeCurrentPage - 1) * pageSize;
  const paginatedStudents = filteredStudents.slice(startIndex, startIndex + pageSize);

  const displayStart = filteredStudents.length === 0 ? 0 : startIndex + 1;
  const displayEnd = Math.min(startIndex + pageSize, filteredStudents.length);

  const handlePageChange = (newPage) => {
    setCurrentPage(newPage);
    if (tableTopRef.current) {
      tableTopRef.current.scrollIntoView({ behavior: 'smooth', block: 'start' });
    }
  };

  return (
    <div className="student-management-page">
      {notification && (
        <div className={`fixed top-5 right-5 z-50 px-4 py-3 rounded-lg shadow-lg flex items-center gap-2 text-white ${notification.type === 'error' ? 'bg-red-600' : 'bg-green-600'}`} style={{ zIndex: 9999 }}>
          {notification.type === 'error' ? <AlertCircle size={20} /> : <CheckCircle size={20} />}
          <span>{notification.message}</span>
        </div>
      )}

      {/* Thống kê tổng quan */}
      <div className="student-stats-section">
        <h2>Tổng quan học sinh</h2>
        <div className="student-stats-grid">
          <div className="student-stat-card blue">
            <div className="student-stat-icon"><Users size={22} /></div>
            <div className="student-stat-info">
              <span>Tổng số học sinh</span>
              <strong>{stats.total}</strong>
            </div>
          </div>
          <div className="student-stat-card green">
            <div className="student-stat-icon"><UserCheck size={22} /></div>
            <div className="student-stat-info">
              <span>Đang học</span>
              <strong>{stats.active}</strong>
            </div>
          </div>
          <div className="student-stat-card orange">
            <div className="student-stat-icon"><Clock size={22} /></div>
            <div className="student-stat-info">
              <span>Tạm nghỉ</span>
              <strong>{stats.paused}</strong>
            </div>
          </div>
          <div className="student-stat-card red">
            <div className="student-stat-icon"><UserX size={22} /></div>
            <div className="student-stat-info">
              <span>Đã thôi học</span>
              <strong>{stats.dropped}</strong>
            </div>
          </div>
        </div>
      </div>

      {/* Panel chính */}
      <div className="student-panel" ref={tableTopRef}>
        <div className="student-panel-heading">
          <div>
            <h2>Danh sách học sinh toàn trường</h2>
            <p>Quản lý hồ sơ, thông tin liên lạc và trạng thái học tập của học sinh</p>
          </div>

          <div style={{ display: 'flex', gap: '10px', alignItems: 'center' }}>
            <button
              type="button"
              className="import-account-button"
              onClick={() => setShowImportModal(true)}
              style={{
                display: 'inline-flex',
                alignItems: 'center',
                gap: '8px',
                height: '40px',
                padding: '0 18px',
                border: 'none',
                borderRadius: '10px',
                background: 'linear-gradient(180deg, #22c55e 0%, #16a34a 100%)',
                color: '#ffffff',
                fontSize: '13px',
                fontWeight: '700',
                cursor: 'pointer',
                boxShadow: '0 8px 18px rgba(22, 163, 74, 0.2)'
              }}
            >
              <Upload size={16} color="#ffffff" />
              <span>Nhập từ File</span>
            </button>

            <button 
              onClick={() => {
                setFormData({ full_name: '', birthday: '', gender: 'Nam', parent_phonenumber: '', parent_name: '', parent_email: '', 'e-mail': '', class_id: '', status: 'Đang học' });
                setShowAddModal(true);
              }}
              className="primary-button"
            >
              <Plus size={16} /> Thêm học sinh
            </button>
          </div>
        </div>

        {/* Thanh tìm kiếm và bộ lọc chuẩn thiết kế (Icon kính lúp nằm bên phải ô tìm kiếm) */}
        <div className="student-filters" style={{ display: 'flex', gap: '12px', flexWrap: 'wrap', alignItems: 'center' }}>
          <div className="student-search-right" style={{ flex: 1, minWidth: '260px', position: 'relative' }}>
            <input 
              type="text" 
              placeholder="Tìm kiếm theo tên, số điện thoại..." 
              value={searchTerm}
              onChange={(e) => { setSearchTerm(e.target.value); setCurrentPage(1); }}
              style={{ width: '100%', height: '40px', padding: '0 40px 0 16px', borderRadius: '10px', border: '1px solid #dfe7f2', backgroundColor: '#fff', fontSize: '13px', outline: 'none' }}
            />
            <span style={{ position: 'absolute', right: '14px', top: '50%', transform: 'translateY(-50%)', color: '#94a3b8', display: 'flex', pointerEvents: 'none' }}>
              <Search size={16} />
            </span>
          </div>

          {/* Bộ lọc Khối */}
          <div style={{ minWidth: '150px' }}>
            <select 
              value={selectedGradeFilter} 
              onChange={(e) => {
                setSelectedGradeFilter(e.target.value);
                setSelectedClassFilter('');
                setCurrentPage(1);
              }}
              style={{ width: '100%', height: '40px', padding: '0 12px', borderRadius: '10px', border: '1px solid #dfe7f2', backgroundColor: '#fff', fontSize: '13px', color: '#172033', outline: 'none', cursor: 'pointer' }}
            >
              <option value="">Tất cả các khối</option>
              <option value="10">Khối 10</option>
              <option value="11">Khối 11</option>
              <option value="12">Khối 12</option>
            </select>
          </div>

          {/* Bộ lọc Lớp */}
          <div style={{ minWidth: '150px' }}>
            <select 
              value={selectedClassFilter} 
              onChange={(e) => { setSelectedClassFilter(e.target.value); setCurrentPage(1); }}
              style={{ width: '100%', height: '40px', padding: '0 12px', borderRadius: '10px', border: '1px solid #dfe7f2', backgroundColor: '#fff', fontSize: '13px', color: '#172033', outline: 'none', cursor: 'pointer' }}
            >
              <option value="">Tất cả các lớp</option>
              {classList
                .filter(c => !selectedGradeFilter || (c.name && c.name.startsWith(selectedGradeFilter)))
                .map(c => (
                  <option key={c.id} value={c.id}>{c.name}</option>
                ))}
            </select>
          </div>

          {/* Bộ lọc Trạng thái học sinh */}
          <div style={{ minWidth: '160px' }}>
            <select 
              value={selectedStatusFilter} 
              onChange={(e) => { setSelectedStatusFilter(e.target.value); setCurrentPage(1); }}
              style={{ width: '100%', height: '40px', padding: '0 12px', borderRadius: '10px', border: '1px solid #dfe7f2', backgroundColor: '#fff', fontSize: '13px', color: '#172033', outline: 'none', cursor: 'pointer' }}
            >
              <option value="">Tất cả trạng thái</option>
              <option value="Đang học">Đang học</option>
              <option value="Tạm nghỉ">Tạm nghỉ</option>
              <option value="Đã thôi học">Đã thôi học</option>
            </select>
          </div>

          <button onClick={() => {
            sessionStorage.removeItem(CACHE_KEY);
            fetchStudents(false);
          }} className="refresh-button" title="Làm mới">
            <RefreshCw size={15} /> Làm mới
          </button>
        </div>

        {/* Bảng dữ liệu học sinh */}
        <div className="student-table-wrap">
          <table className="student-table">
            <thead>
              <tr>
                <th style={{ width: '44px', textAlign: 'center' }}>STT</th>
                <th style={{ whiteSpace: 'nowrap' }}>Họ và tên</th>
                <th style={{ whiteSpace: 'nowrap' }}>Ngày sinh</th>
                <th style={{ whiteSpace: 'nowrap' }}>Giới tính</th>
                <th style={{ whiteSpace: 'nowrap' }}>Lớp</th>
                <th style={{ whiteSpace: 'nowrap' }}>Trạng thái</th>
                <th style={{ whiteSpace: 'nowrap' }}>Phụ huynh &amp; SĐT</th>
                <th style={{ whiteSpace: 'nowrap' }}>Gmail phụ huynh</th>
                <th style={{ textAlign: 'center', width: '118px', whiteSpace: 'nowrap' }}>Thao tác</th>
              </tr>
            </thead>
            <tbody>
              {loading && students.length === 0 ? (
                <tr>
                  <td colSpan="9" style={{ padding: '16px 20px' }}>
                    <SkeletonTable rows={5} columns={9} />
                  </td>
                </tr>
              ) : paginatedStudents.length === 0 ? (
                <tr><td colSpan="9" style={{ textAlign: 'center', padding: '40px', color: '#64748b' }}>Không tìm thấy học sinh nào trong cơ sở dữ liệu</td></tr>
              ) : (
                paginatedStudents.map((student) => {
                  return (
                    <tr
                      key={student.id}
                      title="Nhấn đúp để xem thông tin"
                      onDoubleClick={(e) => {
                        if (!e.target.closest('button')) handleOpenDetail(student); // nhấn đúp vào nút thì nút xử lý
                      }}
                    >
                      <td style={{ textAlign: 'center', fontWeight: 600, color: '#64748b' }}>
                        {student.originalIndex}
                      </td>
                      <td>
                        <span 
                          onClick={() => handleOpenDetail(student)}
                          style={{ fontWeight: 600, color: '#2563eb', cursor: 'pointer' }}
                          title="Bấm để xem chi tiết"
                        >
                          {student.full_name}
                        </span>
                      </td>
                      <td>{formatDate(student.birthday)}</td>
                      <td>{student.gender}</td>
                      <td style={{ whiteSpace: 'nowrap' }}><span className="px-2.5 py-1 bg-blue-50 text-blue-700 rounded-md text-xs font-semibold">{student.current_class}</span></td>
                      <td>
                        <span className={`student-status ${
                          student.status === 'Đang học' ? 'active' :
                          student.status === 'Tạm nghỉ' ? 'paused' : 'inactive'
                        }`}>
                          {student.status}
                        </span>
                      </td>
                      <td>
                        <div style={{ display: 'flex', flexDirection: 'column', gap: '2px' }}>
                          <span style={{ fontWeight: 600, color: '#0f172a' }}>{student.parent_name || '---'}</span>
                          <small style={{ color: '#64748b', fontSize: '12px' }}>{student.phone_number || student.parent_phonenumber || '---'}</small>
                        </div>
                      </td>
                      <td style={{ maxWidth: '210px', wordBreak: 'break-word' }}>
                        <span style={{ color: student.parent_email ? '#1d4ed8' : '#94a3b8', fontWeight: student.parent_email ? 500 : 400, fontSize: '12.5px' }}>
                          {student.parent_email || 'Chưa có Gmail'}
                        </span>
                      </td>
                      <td style={{ width: '118px', whiteSpace: 'nowrap' }}>
                        <div className="row-actions" style={{ justifyContent: 'center', display: 'flex', gap: '6px' }}>
                          <button 
                            onClick={() => handleOpenDetail(student)} 
                            title="Xem chi tiết"
                            style={{ padding: '6px', borderRadius: '6px', border: '1px solid #cbd5e1', backgroundColor: '#fff', color: '#2563eb', cursor: 'pointer', display: 'flex', alignItems: 'center', justifyContent: 'center' }}
                          >
                            <Eye size={15} />
                          </button>
                          <button 
                            onClick={() => {
                              setSelectedStudent(student);
                              setFormData({
                                full_name: student.full_name || '',
                                birthday: getBirthdayForInput(student.birthday),
                                gender: student.gender === 'female' || student.gender === 'Female' || student.gender === 'Nữ' ? 'Nữ' : 'Nam',
                                parent_phonenumber: student.phone_number || student.parent_phonenumber || '',
                                parent_name: student.parent_name || '',
                                parent_email: student.parent_email || '',
                                'e-mail': student['e-mail'] || student.email || '',
                                class_id: student.class_id || '',
                                status: student.status || 'Đang học'
                              });
                              setShowEditModal(true);
                            }} 
                            title="Chỉnh sửa"
                            style={{ padding: '6px', borderRadius: '6px', border: '1px solid #cbd5e1', backgroundColor: '#fff', color: '#475569', cursor: 'pointer', display: 'flex', alignItems: 'center', justifyContent: 'center' }}
                          >
                            <Edit size={15} />
                          </button>
                          <button 
                            onClick={() => handleDelete(student.id)} 
                            title="Xóa/Thôi học" 
                            style={{ padding: '6px', borderRadius: '6px', border: '1px solid #fecaca', backgroundColor: '#fff', color: '#dc2626', cursor: 'pointer', display: 'flex', alignItems: 'center', justifyContent: 'center' }}
                          >
                            <Trash2 size={15} />
                          </button>
                        </div>
                      </td>
                    </tr>
                  );
                })
              )}
            </tbody>
          </table>
        </div>

        {/* Thanh phân trang */}
        <div className="class-pagination" style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', padding: '16px 28px' }}>
          <span>Hiển thị {displayStart}-{displayEnd} trên {filteredStudents.length} học sinh</span>
          <div style={{ display: 'flex', gap: '6px' }}>
            <button 
              disabled={safeCurrentPage === 1} 
              onClick={() => handlePageChange(1)}
              title="Trang đầu"
            >
              <ChevronLeft size={16} />
            </button>
            <button 
              disabled={safeCurrentPage === 1} 
              onClick={() => handlePageChange(Math.max(1, safeCurrentPage - 1))}
              title="Trang trước"
            >
              <ChevronLeft size={16} />
            </button>
            {Array.from({ length: totalPages }, (_, i) => i + 1).map(page => (
              <button 
                key={page} 
                className={safeCurrentPage === page ? 'current-page' : ''} 
                onClick={() => handlePageChange(page)}
              >
                {page}
              </button>
            ))}
            <button 
              disabled={totalPages === 0 || safeCurrentPage === totalPages} 
              onClick={() => handlePageChange(Math.min(totalPages, safeCurrentPage + 1))}
              title="Trang sau"
            >
              <ChevronRight size={16} />
            </button>
            <button 
              disabled={totalPages === 0 || safeCurrentPage === totalPages} 
              onClick={() => handlePageChange(totalPages)}
              title="Trang cuối"
            >
              <ChevronRight size={16} />
            </button>
          </div>
        </div>
      </div>

      {showImportModal && (
        <ImportFileModal
          title="Nhập danh sách học sinh từ File"
          columns="Họ và tên*, Ngày sinh (dd/mm/yyyy), Giới tính (Nam/Nữ), Lớp, Họ tên phụ huynh, Số điện thoại phụ huynh, Email phụ huynh, Email học sinh"
          url="/api/import/students"
          label="học sinh"
          onClose={() => setShowImportModal(false)}
          onImported={(message) => {
            setShowImportModal(false);
            showNotify(message);
            sessionStorage.removeItem(CACHE_KEY);
            fetchStudents(true);
          }}
        />
      )}

      {/* Modal Thêm học sinh mới */}
      {showAddModal && (
        <div className="student-modal-overlay">
          <div className="student-modal-container">
            <div className="student-modal-header">
              <div className="student-modal-title-wrap">
                <h3>Thêm học sinh mới</h3>
                <p>Tạo hồ sơ học sinh mới trong hệ thống quản lý.</p>
              </div>
              <button onClick={() => setShowAddModal(false)} className="student-modal-close" title="Đóng"><X size={18} /></button>
            </div>
            <form onSubmit={handleCreateStudent} className="student-modal-form">
              <div className="form-group">
                <label>Họ và tên *</label>
                <input type="text" required value={formData.full_name} onChange={(e) => setFormData({...formData, full_name: e.target.value})} placeholder="Nhập họ và tên học sinh" />
              </div>
              <div className="form-group">
                <label>Ngày tháng năm sinh</label>
                <VietnameseDateInput
                  value={formData.birthday}
                  onChange={(val) => setFormData({ ...formData, birthday: val })}
                  minYear={1995}
                />
              </div>
              <div className="form-row-3">
                <div className="form-group">
                  <label>Giới tính</label>
                  <select value={formData.gender} onChange={(e) => setFormData({...formData, gender: e.target.value})}>
                    <option value="Nam">Nam</option>
                    <option value="Nữ">Nữ</option>
                  </select>
                </div>
                <div className="form-group">
                  <label>Gán vào lớp</label>
                  <select value={formData.class_id} onChange={(e) => setFormData({...formData, class_id: e.target.value})}>
                    <option value="">-- Chưa phân lớp --</option>
                    {classList.map(c => (<option key={c.id} value={c.id}>{c.name}</option>))}
                  </select>
                </div>
                <div className="form-group">
                  <label>Trạng thái</label>
                  <select value={formData.status} onChange={(e) => setFormData({...formData, status: e.target.value})}>
                    <option value="Đang học">Đang học</option>
                    <option value="Tạm nghỉ">Tạm nghỉ</option>
                  </select>
                </div>
              </div>
              <div className="form-row">
                <div className="form-group">
                  <label>Họ tên phụ huynh</label>
                  <input type="text" value={formData.parent_name} onChange={(e) => setFormData({...formData, parent_name: e.target.value})} placeholder="Nhập họ tên phụ huynh" />
                </div>
                <div className="form-group">
                  <label>Số điện thoại phụ huynh</label>
                  <input type="text" value={formData.parent_phonenumber} onChange={(e) => setFormData({...formData, parent_phonenumber: e.target.value})} placeholder="Nhập số điện thoại" />
                </div>
              </div>
              <div className="form-group">
                <label>Gmail phụ huynh (Tự động liên kết / cấp quyền tài khoản Phụ huynh)</label>
                <input type="email" value={formData.parent_email} onChange={(e) => setFormData({...formData, parent_email: e.target.value})} placeholder="phuhuynh@gmail.com" />
              </div>
              <div className="student-modal-actions">
                <button type="button" onClick={() => setShowAddModal(false)} className="secondary-button">Hủy</button>
                <button type="submit" className="primary-button">Thêm học sinh</button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* Modal Chỉnh sửa thông tin học sinh */}
      {showEditModal && (
        <div className="student-modal-overlay">
          <div className="student-modal-container">
            <div className="student-modal-header">
              <div className="student-modal-title-wrap">
                <h3>Chỉnh sửa thông tin học sinh</h3>
                <p>Cập nhật hồ sơ và thông tin liên lạc của học sinh.</p>
              </div>
              <button onClick={() => setShowEditModal(false)} className="student-modal-close" title="Đóng"><X size={18} /></button>
            </div>
            <form onSubmit={handleUpdateStudent} className="student-modal-form">
              <div className="form-group">
                <label>Họ và tên *</label>
                <input type="text" required value={formData.full_name} onChange={(e) => setFormData({...formData, full_name: e.target.value})} />
              </div>
              <div className="form-group">
                <label>Ngày tháng năm sinh</label>
                <VietnameseDateInput
                  value={formData.birthday}
                  onChange={(val) => setFormData({ ...formData, birthday: val })}
                  minYear={1995}
                />
              </div>
              <div className="form-row-3">
                <div className="form-group">
                  <label>Giới tính</label>
                  <select value={formData.gender} onChange={(e) => setFormData({...formData, gender: e.target.value})}>
                    <option value="Nam">Nam</option>
                    <option value="Nữ">Nữ</option>
                  </select>
                </div>
                <div className="form-group">
                  <label>Lớp học</label>
                  <select value={formData.class_id} onChange={(e) => setFormData({...formData, class_id: e.target.value})}>
                    <option value="">-- Chưa phân lớp --</option>
                    {classList.map(c => (<option key={c.id} value={c.id}>{c.name}</option>))}
                  </select>
                </div>
                <div className="form-group">
                  <label>Trạng thái</label>
                  <select value={formData.status} onChange={(e) => setFormData({...formData, status: e.target.value})}>
                    <option value="Đang học">Đang học</option>
                    <option value="Tạm nghỉ">Tạm nghỉ</option>
                    <option value="Đã thôi học">Đã thôi học</option>
                  </select>
                </div>
              </div>
              <div className="form-row">
                <div className="form-group">
                  <label>Họ tên phụ huynh</label>
                  <input type="text" value={formData.parent_name} onChange={(e) => setFormData({...formData, parent_name: e.target.value})} />
                </div>
                <div className="form-group">
                  <label>Số điện thoại phụ huynh</label>
                  <input type="text" value={formData.parent_phonenumber} onChange={(e) => setFormData({...formData, parent_phonenumber: e.target.value})} />
                </div>
              </div>
              <div className="form-group">
                <label>Email phụ huynh</label>
                <input type="email" value={formData.parent_email} onChange={(e) => setFormData({...formData, parent_email: e.target.value})} />
              </div>
              <div className="student-modal-actions">
                <button type="button" onClick={() => setShowEditModal(false)} className="secondary-button">Hủy</button>
                <button type="submit" className="primary-button">Cập nhật</button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* Modal Thông tin chi tiết học sinh */}
      {showDetailModal && selectedStudent && (
        <div className="student-modal-overlay">
          <div className="student-modal-container" style={{ maxWidth: '750px', width: '90%' }}>
            <div className="student-modal-header">
              <div className="student-modal-title-wrap">
                <h3>Thông tin chi tiết học sinh</h3>
                <p>Xem toàn bộ hồ sơ, lớp học và lịch sử báo cáo của học sinh.</p>
              </div>
              <button onClick={() => setShowDetailModal(false)} className="student-modal-close" title="Đóng"><X size={18} /></button>
            </div>
            <div className="student-modal-form">
              <div className="detail-item"><span>Họ và tên:</span><strong>{selectedStudent.full_name}</strong></div>
              <div className="detail-item"><span>Ngày sinh:</span><strong>{formatDate(selectedStudent.birthday)}</strong></div>
              <div className="detail-item"><span>Giới tính:</span><strong>{selectedStudent.gender}</strong></div>
              <div className="detail-item"><span>Lớp hiện tại:</span><strong className="text-blue-600">{selectedStudent.current_class}</strong></div>
              <div className="detail-item"><span>Họ tên Phụ huynh:</span><strong>{selectedStudent.parent_name || 'Chưa cập nhật'}</strong></div>
              <div className="detail-item"><span>SĐT Phụ huynh:</span><strong>{selectedStudent.parent_phonenumber || selectedStudent.phone_number || '---'}</strong></div>
              <div className="detail-item"><span>Gmail Phụ huynh:</span><strong>{selectedStudent.parent_email || '---'}</strong></div>
              <div className="detail-item"><span>Trạng thái:</span><strong className="text-green-600">{selectedStudent.status}</strong></div>
              
              <div className="form-group" style={{ marginTop: '16px' }}>
                <label style={{ fontWeight: '700', color: '#1e293b', marginBottom: '8px', display: 'block' }}>Lịch sử báo cáo & Ghi chú:</label>
                <div className="detail-notes-box" style={{ maxHeight: '280px', overflowY: 'auto', border: '1px solid #e2e8f0', borderRadius: '8px', padding: '12px', background: '#f8fafc' }}>
                  {selectedStudent.notes && selectedStudent.notes.length > 0 ? (
                    selectedStudent.notes.map((n, idx) => (
                      <div key={idx} className="report-item" style={{ marginBottom: '12px', paddingBottom: '12px', borderBottom: '1px solid #e2e8f0', position: 'relative' }}>
                        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', fontSize: '12px', color: '#64748b', marginBottom: '4px' }}>
                          <div>
                            <span style={{ fontWeight: '600', color: '#2563eb', marginRight: '10px' }}>GV: {n.teacher_name || n.teacher || 'Chưa rõ'}</span>
                            <span>{n.created_at || n.time || '---'}</span>
                          </div>
                          <div style={{ display: 'flex', gap: '6px' }}>
                            <button type="button" onClick={() => handleDeleteReport(idx)} title="Xóa" style={{ background: '#fef2f2', border: '1px solid #fecaca', borderRadius: '6px', padding: '5px 8px', cursor: 'pointer', color: '#dc2626', fontSize: '11px', fontWeight: '500' }}>
                              <Trash2 size={12} /> Xóa
                            </button>
                          </div>
                        </div>
                        <p style={{ margin: 0, fontSize: '13px', color: '#334155' }}>{n.content || n.message}</p>
                      </div>
                    ))
                  ) : (
                    <p style={{ textAlign: 'center', color: '#64748b', fontSize: '13px', margin: '10px 0' }}>Chưa có báo cáo nào.</p>
                  )}
                </div>
              </div>
              <div className="student-modal-actions" style={{ marginTop: '16px' }}>
                <button onClick={() => setShowDetailModal(false)} className="primary-button">Đóng</button>
              </div>
            </div>
          </div>
        </div>
      )}
      {confirmModal.open && (
        <ConfirmModal
          title={confirmModal.title}
          message={confirmModal.message}
          confirmText={confirmModal.confirmText}
          cancelText="Hủy"
          variant={confirmModal.variant}
          onConfirm={confirmModal.onConfirm}
          onCancel={closeConfirmModal}
        />
      )}
    </div>
  );
}