import { useState, useEffect, useRef, useMemo, useCallback } from 'react';
import { 
  Users, UserCheck, UserX, Search, RefreshCw, 
  Plus, Eye, Edit, Trash2, X, CheckCircle, AlertCircle, ChevronLeft, ChevronRight 
} from 'lucide-react';
import { getAuthHeaders } from '../../../utils/AuthSession';
import { SkeletonTable } from '../../common/SkeletonLoader';
import ConfirmModal from '../../common/ConfirmModal';
import VietnameseDateInput from '../../common/VietnameseDateInput';

export default function ParentManagementPanel() {
  const [parents, setParents] = useState([]);
  const [stats, setStats] = useState({ total: 0, active: 0, inactive: 0 });
  const [loading, setLoading] = useState(true);
  const [searchTerm, setSearchTerm] = useState('');
  const [selectedStatusFilter, setSelectedStatusFilter] = useState('');

  const [currentPage, setCurrentPage] = useState(1);
  const pageSize = 20;
  const tableTopRef = useRef(null);
  
  const [showAddModal, setShowAddModal] = useState(false);
  const [showEditModal, setShowEditModal] = useState(false);
  const [showDetailModal, setShowDetailModal] = useState(false);
  const [selectedParent, setSelectedParent] = useState(null);

  const [formData, setFormData] = useState({
    name: '',
    birthday: '',
    email: '',
    phone_number: '',
    status: 'Hoạt động'
  });

  const [notification, setNotification] = useState(null);
  const [reloadKey, setReloadKey] = useState(0);
  const [submitting, setSubmitting] = useState(false);
  const [confirmModal, setConfirmModal] = useState({
    open: false,
    title: '',
    message: '',
    confirmText: 'Xác nhận',
    variant: 'danger',
    onConfirm: null,
  });

  const closeConfirmModal = () =>
    setConfirmModal({
      open: false,
      title: '',
      message: '',
      confirmText: 'Xác nhận',
      variant: 'danger',
      onConfirm: null,
    });

  const showNotify = useCallback((message, type = 'success') => {
    setNotification({ message, type });
    setTimeout(() => setNotification(null), 3000);
  }, []);

  // Làm mới, sau khi thêm/sửa/vô hiệu hóa: effect bên dưới tải lại
  const fetchParents = () => {
    setLoading(true);
    setReloadKey((key) => key + 1);
  };

  useEffect(() => {
    let ignore = false; // phản hồi của lần tải cũ không ghi đè lần mới
    (async () => {
      try {
        const response = await fetch('/api/v1/parents', { headers: await getAuthHeaders() });
        const result = await response.json();
        if (!ignore && result.success) {
          setParents(result.data);
          setStats(result.stats);
        }
      } catch {
        if (!ignore) showNotify('Lỗi khi tải danh sách phụ huynh', 'error');
      } finally {
        if (!ignore) setLoading(false);
      }
    })();
    return () => {
      ignore = true;
    };
  }, [reloadKey, showNotify]);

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

  const handleCreateParent = async (e) => {
    e.preventDefault();
    setSubmitting(true);
    try {
      const res = await fetch('/api/v1/parents', {
        method: 'POST',
        headers: await getAuthHeaders(),
        body: JSON.stringify(formData)
      });
      const result = await res.json();
      if (result.success) {
        showNotify(result.message || 'Thêm phụ huynh thành công!');
        setShowAddModal(false);
        fetchParents();
        setFormData({ name: '', birthday: '', email: '', phone_number: '', status: 'Hoạt động' });
      } else {
        showNotify(result.error || 'Thêm thất bại', 'error');
      }
    } catch {
      showNotify('Lỗi kết nối server', 'error');
    } finally {
      setSubmitting(false);
    }
  };

  const handleUpdateParent = async (e) => {
    e.preventDefault();
    if (!selectedParent) return;
    setSubmitting(true);
    try {
      const res = await fetch(`/api/v1/parents/${selectedParent.id}`, {
        method: 'PUT',
        headers: await getAuthHeaders(),
        body: JSON.stringify(formData)
      });
      const result = await res.json();
      if (result.success) {
        showNotify(result.message || 'Cập nhật thông tin thành công!');
        setShowEditModal(false);
        fetchParents();
      } else {
        showNotify(result.error || 'Cập nhật thất bại', 'error');
      }
    } catch {
      showNotify('Lỗi kết nối server', 'error');
    } finally {
      setSubmitting(false);
    }
  };

  const handleDelete = (parentId) => {
    const targetParent = parents.find((p) => p.id === parentId);
    const parentLabel = targetParent?.name ? `"${targetParent.name}"` : 'này';
    setConfirmModal({
      open: true,
      title: 'Xác nhận xóa phụ huynh',
      message: `Bạn có chắc chắn muốn xóa / vô hiệu hóa tài khoản phụ huynh ${parentLabel} không?`,
      confirmText: 'Xác nhận xóa',
      variant: 'danger',
      onConfirm: async () => {
        try {
          const res = await fetch(`/api/v1/parents/${parentId}`, { method: 'DELETE', headers: await getAuthHeaders() });
          const result = await res.json();
          if (result.success) {
            showNotify('Đã cập nhật trạng thái phụ huynh');
            fetchParents();
          } else {
            showNotify(result.error || 'Xóa phụ huynh thất bại', 'error');
          }
        } catch {
          showNotify('Lỗi thao tác', 'error');
        } finally {
          closeConfirmModal();
        }
      },
    });
  };

  const handleOpenDetail = async (parent) => {
    try {
      const res = await fetch(`/api/v1/parents/${parent.id}`, { headers: await getAuthHeaders() });
      const result = await res.json();
      setSelectedParent(result.success ? result.data : parent);
      setShowDetailModal(true);
    } catch {
      setSelectedParent(parent);
      setShowDetailModal(true);
    }
  };

  const filteredParents = useMemo(() => {
    const keyword = searchTerm.trim().toLowerCase();
    return parents.filter(p => {
      const matchesSearch = 
        !keyword ||
        (p.name && p.name.toLowerCase().includes(keyword)) ||
        (p.phone_number && p.phone_number.includes(keyword)) ||
        (p.email && p.email.toLowerCase().includes(keyword));

      const matchesStatus = 
        !selectedStatusFilter || 
        p.status === selectedStatusFilter;

      return matchesSearch && matchesStatus;
    });
  }, [parents, searchTerm, selectedStatusFilter]);

  const totalPages = Math.ceil(filteredParents.length / pageSize) || 1;
  const safeCurrentPage = totalPages === 0 ? 1 : Math.min(currentPage, totalPages);
  const startIndex = (safeCurrentPage - 1) * pageSize;
  const paginatedParents = filteredParents.slice(startIndex, startIndex + pageSize);

  const displayStart = filteredParents.length === 0 ? 0 : startIndex + 1;
  const displayEnd = Math.min(startIndex + pageSize, filteredParents.length);

  return (
    <div className="parent-management-page">
      {notification && (
        <div className={`fixed top-5 right-5 z-50 px-4 py-3 rounded-lg shadow-lg flex items-center gap-2 text-white ${notification.type === 'error' ? 'bg-red-600' : 'bg-green-600'}`} style={{ zIndex: 9999 }}>
          {notification.type === 'error' ? <AlertCircle size={20} /> : <CheckCircle size={20} />}
          <span>{notification.message}</span>
        </div>
      )}

      {/* Thống kê tổng quan */}
      <div className="parent-stats-section">
        <h2>Tổng quan phụ huynh</h2>
        <div className="parent-stats-grid">
          <div className="parent-stat-card blue">
            <div className="parent-stat-icon"><Users size={22} /></div>
            <div className="parent-stat-info">
              <span>Tổng số phụ huynh</span>
              <strong>{stats.total}</strong>
            </div>
          </div>
          <div className="parent-stat-card green">
            <div className="parent-stat-icon"><UserCheck size={22} /></div>
            <div className="parent-stat-info">
              <span>Đang hoạt động</span>
              <strong>{stats.active}</strong>
            </div>
          </div>
          <div className="parent-stat-card red">
            <div className="parent-stat-icon"><UserX size={22} /></div>
            <div className="parent-stat-info">
              <span>Đã khóa / Không hoạt động</span>
              <strong>{stats.inactive}</strong>
            </div>
          </div>
        </div>
      </div>

      {/* Panel chính */}
      <div className="parent-panel" ref={tableTopRef}>
        <div className="parent-panel-heading">
          <div>
            <h2>Danh sách phụ huynh học sinh</h2>
            <p>Quản lý thông tin liên lạc, tài khoản và hồ sơ phụ huynh</p>
          </div>
          <button 
            onClick={() => {
              setFormData({ name: '', birthday: '', email: '', phone_number: '', status: 'Hoạt động' });
              setShowAddModal(true);
            }}
            className="primary-button"
          >
            <Plus size={16} /> Thêm phụ huynh
          </button>
        </div>

        {/* Thanh tìm kiếm và bộ lọc */}
        <div className="parent-filters" style={{ display: 'flex', gap: '12px', flexWrap: 'wrap', alignItems: 'center' }}>
          <div className="parent-search-right" style={{ flex: 1, minWidth: '260px', position: 'relative' }}>
            <input 
              type="text" 
              placeholder="Tìm kiếm theo tên, email, số điện thoại..." 
              value={searchTerm}
              onChange={(e) => { setSearchTerm(e.target.value); setCurrentPage(1); }}
              style={{ width: '100%', height: '40px', padding: '0 40px 0 16px', borderRadius: '10px', border: '1px solid #dfe7f2', backgroundColor: '#fff', fontSize: '13px', outline: 'none' }}
            />
            <span style={{ position: 'absolute', right: '14px', top: '50%', transform: 'translateY(-50%)', color: '#94a3b8', display: 'flex', pointerEvents: 'none' }}>
              <Search size={16} />
            </span>
          </div>

          <div style={{ minWidth: '160px' }}>
            <select 
              value={selectedStatusFilter} 
              onChange={(e) => { setSelectedStatusFilter(e.target.value); setCurrentPage(1); }}
              style={{ width: '100%', height: '40px', padding: '0 12px', borderRadius: '10px', border: '1px solid #dfe7f2', backgroundColor: '#fff', fontSize: '13px', color: '#172033', outline: 'none', cursor: 'pointer' }}
            >
              <option value="">Tất cả trạng thái</option>
              <option value="Hoạt động">Hoạt động</option>
              <option value="Đã khóa">Đã khóa</option>
            </select>
          </div>

          <button onClick={fetchParents} className="refresh-button" title="Làm mới">
            <RefreshCw size={15} /> Làm mới
          </button>
        </div>

        {/* Bảng dữ liệu */}
        <div className="parent-table-wrap">
          <table className="parent-table">
            <thead>
              <tr>
                <th style={{ width: '60px', textAlign: 'center' }}>STT</th>
                <th style={{ width: '25%' }}>Họ và tên</th>
                <th style={{ width: '15%' }}>Ngày sinh</th>
                <th style={{ width: '22%' }}>Email</th>
                <th style={{ width: '15%' }}>Số điện thoại</th>
                <th style={{ width: '12%' }}>Trạng thái</th>
                <th style={{ textAlign: 'center', width: '110px' }}>THAO TÁC</th>
              </tr>
            </thead>
            <tbody>
              {loading && parents.length === 0 ? (
                <tr>
                  <td colSpan="7" style={{ padding: "16px 20px" }}>
                    <SkeletonTable rows={5} columns={7} />
                  </td>
                </tr>
              ) : paginatedParents.length === 0 ? (
                <tr><td colSpan="7" style={{ textAlign: 'center', padding: '40px', color: '#64748b' }}>Không tìm thấy phụ huynh nào</td></tr>
              ) : (
                paginatedParents.map((parent, index) => {
                  const absoluteIndex = startIndex + index + 1;
                  return (
                    <tr key={parent.id}>
                      <td style={{ textAlign: 'center', fontWeight: 600, color: '#64748b' }}>{absoluteIndex}</td>
                      <td>
                        <span 
                          onClick={() => handleOpenDetail(parent)}
                          style={{ fontWeight: 600, color: '#2563eb', cursor: 'pointer' }}
                        >
                          {parent.name}
                        </span>
                      </td>
                      <td>{formatDate(parent.birthday)}</td>
                      <td>{parent.email || '---'}</td>
                      <td>{parent.phone_number || '---'}</td>
                      <td>
                        <span className={`parent-status ${parent.status === 'Hoạt động' ? 'active' : 'inactive'}`}>
                          {parent.status}
                        </span>
                      </td>
                      <td>
                        <div className="row-actions" style={{ justifyContent: 'center', display: 'flex', gap: '6px' }}>
                          <button onClick={() => handleOpenDetail(parent)} title="Xem chi tiết">
                            <Eye size={15} />
                          </button>
                          <button 
                            onClick={() => {
                              setSelectedParent(parent);
                              setFormData({
                                name: parent.name || '',
                                birthday: getBirthdayForInput(parent.birthday),
                                email: parent.email || '',
                                phone_number: parent.phone_number || '',
                                status: parent.status || 'Hoạt động'
                              });
                              setShowEditModal(true);
                            }} 
                            title="Chỉnh sửa"
                          >
                            <Edit size={15} />
                          </button>
                          <button onClick={() => handleDelete(parent.id)} title="Vô hiệu hóa">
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

        {/* Phân trang */}
        <div className="parent-pagination" style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', padding: '16px 28px' }}>
          <span>Hiển thị {displayStart}-{displayEnd} trên {filteredParents.length} phụ huynh</span>
          <div style={{ display: 'flex', gap: '6px' }}>
            <button disabled={safeCurrentPage === 1} onClick={() => setCurrentPage(1)}><ChevronLeft size={16} /></button>
            <button disabled={safeCurrentPage === 1} onClick={() => setCurrentPage(Math.max(1, safeCurrentPage - 1))}><ChevronLeft size={16} /></button>
            {Array.from({ length: totalPages }, (_, i) => i + 1).map(page => (
              <button key={page} className={safeCurrentPage === page ? 'current-page' : ''} onClick={() => setCurrentPage(page)}>{page}</button>
            ))}
            <button disabled={totalPages === 0 || safeCurrentPage === totalPages} onClick={() => setCurrentPage(Math.min(totalPages, safeCurrentPage + 1))}><ChevronRight size={16} /></button>
            <button disabled={totalPages === 0 || safeCurrentPage === totalPages} onClick={() => setCurrentPage(totalPages)}><ChevronRight size={16} /></button>
          </div>
        </div>
      </div>

      {/* Modal Thêm */}
      {showAddModal && (
        <div className="parent-modal-overlay">
          <div className="parent-modal-container">
            <div className="parent-modal-header">
              <div className="parent-modal-title-wrap">
                <h3>Thêm phụ huynh mới</h3>
                <p>Nhập thông tin hồ sơ phụ huynh vào hệ thống.</p>
              </div>
              <button onClick={() => setShowAddModal(false)} className="parent-modal-close"><X size={18} /></button>
            </div>
            <form onSubmit={handleCreateParent} className="parent-modal-form">
              <div className="form-group">
                <label>Họ và tên *</label>
                <input type="text" required value={formData.name} onChange={(e) => setFormData({...formData, name: e.target.value})} placeholder="Nhập họ và tên" />
              </div>
              <div className="form-group">
                <label>Ngày tháng năm sinh</label>
                <VietnameseDateInput
                  value={formData.birthday}
                  onChange={(val) => setFormData({ ...formData, birthday: val })}
                  minYear={1940}
                />
              </div>
              <div className="form-group">
                <label>Trạng thái</label>
                <select value={formData.status} onChange={(e) => setFormData({...formData, status: e.target.value})}>
                  <option value="Hoạt động">Hoạt động</option>
                  <option value="Đã khóa">Đã khóa</option>
                </select>
              </div>
              <div className="form-group">
                <label>Email</label>
                <input type="email" value={formData.email} onChange={(e) => setFormData({...formData, email: e.target.value})} placeholder="Nhập địa chỉ email" />
              </div>
              <div className="form-group">
                <label>Số điện thoại</label>
                <input type="text" value={formData.phone_number} onChange={(e) => setFormData({...formData, phone_number: e.target.value})} placeholder="Nhập số điện thoại" />
              </div>
              <div className="parent-modal-actions">
                <button type="button" onClick={() => setShowAddModal(false)} className="secondary-button" disabled={submitting}>Hủy</button>
                <button type="submit" className="primary-button" disabled={submitting}>
                  {submitting ? (
                    <>
                      <span className="spinner" aria-hidden="true" />
                      <span>Đang thêm...</span>
                    </>
                  ) : (
                    "Thêm phụ huynh"
                  )}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* Modal Sửa */}
      {showEditModal && (
        <div className="parent-modal-overlay">
          <div className="parent-modal-container">
            <div className="parent-modal-header">
              <div className="parent-modal-title-wrap">
                <h3>Chỉnh sửa thông tin phụ huynh</h3>
                <p>Cập nhật hồ sơ và thông tin liên lạc.</p>
              </div>
              <button onClick={() => setShowEditModal(false)} className="parent-modal-close"><X size={18} /></button>
            </div>
            <form onSubmit={handleUpdateParent} className="parent-modal-form">
              <div className="form-group">
                <label>Họ và tên *</label>
                <input type="text" required value={formData.name} onChange={(e) => setFormData({...formData, name: e.target.value})} />
              </div>
              <div className="form-group">
                <label>Ngày tháng năm sinh</label>
                <VietnameseDateInput
                  value={formData.birthday}
                  onChange={(val) => setFormData({ ...formData, birthday: val })}
                  minYear={1940}
                />
              </div>
              <div className="form-group">
                <label>Trạng thái</label>
                <select value={formData.status} onChange={(e) => setFormData({...formData, status: e.target.value})}>
                  <option value="Hoạt động">Hoạt động</option>
                  <option value="Đã khóa">Đã khóa</option>
                </select>
              </div>
              <div className="form-group">
                <label>Email (tài khoản đăng nhập app, không sửa được)</label>
                <input type="email" value={formData.email} readOnly />
              </div>
              <div className="form-group">
                <label>Số điện thoại</label>
                <input type="text" value={formData.phone_number} onChange={(e) => setFormData({...formData, phone_number: e.target.value})} />
              </div>
              <div className="parent-modal-actions">
                <button type="button" onClick={() => setShowEditModal(false)} className="secondary-button" disabled={submitting}>Hủy</button>
                <button type="submit" className="primary-button" disabled={submitting}>
                  {submitting ? (
                    <>
                      <span className="spinner" aria-hidden="true" />
                      <span>Đang lưu...</span>
                    </>
                  ) : (
                    "Cập nhật"
                  )}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* Modal Chi tiết */}
      {showDetailModal && selectedParent && (
        <div className="parent-modal-overlay">
          <div className="parent-modal-container" style={{ maxWidth: '600px', width: '90%' }}>
            <div className="parent-modal-header">
              <div className="parent-modal-title-wrap">
                <h3>Thông tin chi tiết phụ huynh</h3>
                <p>Xem hồ sơ chi tiết của tài khoản.</p>
              </div>
              <button onClick={() => setShowDetailModal(false)} className="parent-modal-close"><X size={18} /></button>
            </div>
            <div className="parent-modal-form">
              <div className="detail-item"><span>Họ và tên:</span><strong>{selectedParent.name}</strong></div>
              <div className="detail-item"><span>Ngày sinh:</span><strong>{formatDate(selectedParent.birthday)}</strong></div>
              <div className="detail-item"><span>Email:</span><strong>{selectedParent.email || '---'}</strong></div>
              <div className="detail-item"><span>Số điện thoại:</span><strong>{selectedParent.phone_number || '---'}</strong></div>
              <div className="detail-item"><span>Trạng thái:</span><strong className="text-green-600">{selectedParent.status}</strong></div>
              
              <div className="parent-modal-actions" style={{ marginTop: '16px' }}>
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