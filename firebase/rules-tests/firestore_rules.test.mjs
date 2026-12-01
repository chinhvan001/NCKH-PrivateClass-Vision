// Kiem tra firebase/firestore.rules (file firebase/firebase.json deploy) tren Firestore emulator (`npm test`, can Java 21).
// Moi truy van o day la truy van app Flutter dang dung (lib/core/services, lib/features/teacher); web admin va cac
// job dung Admin SDK nen khong chiu rules.
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { after, before, beforeEach, describe, test } from 'node:test';
import { assertFails, assertSucceeds, initializeTestEnvironment } from '@firebase/rules-unit-testing';
import {
  collection, deleteDoc, doc, documentId, getDoc, getDocs, query, serverTimestamp, setDoc, setLogLevel, updateDoc,
  where, writeBatch,
} from 'firebase/firestore';

setLogLevel('error'); // assertFails mong doi PERMISSION_DENIED, khong in canh bao cho tung lan

let env;
const as = {
  teacher: () => env.authenticatedContext('t1', { email: 't1@school.vn', email_verified: true }).firestore(),
  otherTeacher: () => env.authenticatedContext('t2').firestore(),
  lockedTeacher: () => env.authenticatedContext('t3').firestore(),
  parent: () => env.authenticatedContext('p1', { email: 'mai@gmail.com', email_verified: true }).firestore(),
  unverifiedParent: () => env.authenticatedContext('p1', { email: 'mai@gmail.com', email_verified: false }).firestore(),
  stranger: () => env.authenticatedContext('nobody', { email: 'x@gmail.com', email_verified: true }).firestore(),
  anonymous: () => env.unauthenticatedContext().firestore(),
};

before(async () => {
  env = await initializeTestEnvironment({
    projectId: 'demo-private-class-vision',
    firestore: { rules: readFileSync(new URL('../firestore.rules', import.meta.url), 'utf8') },
  });
});

after(() => env.cleanup());

beforeEach(async () => {
  await env.clearFirestore();
  await env.withSecurityRulesDisabled(async (context) => {
    const seed = context.firestore();
    const seat = (studentId) => ({ student_id: studentId, row: 1, column: 1, is_present: true, attention_score: null, note: '' });
    const docs = {
      'admins/admin1': { email: 'admin@school.vn', is_active: true },
      'teachers/t1': { name: 'Co Ha', email: 't1@school.vn', is_active: true },
      'teachers/t2': { name: 'Thay Nam', is_active: true },
      'teachers/t3': { name: 'Da nghi', is_active: false },
      'parents/p1': { name: 'Mai', email: 'mai@gmail.com', is_active: true },
      'parents/p2': { name: 'Lan', email: 'lan@gmail.com', is_active: true },
      'students/an': { full_name: 'An', parent_id: 'p1' },
      'students/binh': { full_name: 'Binh', parent_id: '', parent_email: 'mai@gmail.com' },
      'students/chi': { full_name: 'Chi', parent_id: 'p2' },
      'students/an/reports/s1': { session_id: 's1', class_id: 'c1', is_present: true, note: '', avg_concentration: 80 },
      'students/chi/reports/s1': { session_id: 's1', class_id: 'c1', is_present: false, note: 'Nghi om' },
      'classes/c1': { class_name: '11B2', teacher_id: 't1', camera_id: 'cam-1', seat_map: { S01: { student_id: 'an' } } },
      'classes/c2': { class_name: '11B3', teacher_id: 't2', seat_map: {} },
      'class_members/m1': { student_id: 'an', class_id: 'c1', status: 'active' },
      'cameras/cam-1': { camera_name: 'cam-1', room_name: 'P201' },
      'seat_regions/cam-1': { class_id: 'c1', seats: {} },
      'sessions/s1': { class_id: 'c1', teacher_id: 't1', subject: 'Toan', status: 'completed', session_date: '2026-11-24' },
      'sessions/s2': { class_id: 'c2', teacher_id: 't2', subject: 'Van', status: 'scheduled' },
      'session_seats/s1': {
        monitored_students: { S01: seat('an'), S02: seat('chi') },
        student_ids: ['an', 'binh', 'chi', 'dung', 'em'],  // backend ghi; Rules: hoc sinh co trong tiet
      },
      'session_seats/s2': { monitored_students: {} },
      'session_results/s1': { class_id: 'c1', result_map: {} },
      'session_live/s1': { teacher_id: 't1', seats: { S01: { status: 'focused', concentration: 90 } }, alerts: [] },
      'session_live/s2': { teacher_id: 't2', seats: {}, alerts: [] },
    };
    for (const [path, data] of Object.entries(docs)) await setDoc(doc(seed, path), data);
  });
});

describe('khong dang nhap hoac khong co tai khoan', () => {
  test('nguoi la khong doc, khong ghi duoc gi (truoc day rules mo toan bo)', async () => {
    for (const path of ['students/an', 'parents/p1', 'sessions/s1', 'classes/c1', 'teachers/t1', 'admins/admin1']) {
      await assertFails(getDoc(doc(as.anonymous(), path)));
    }
    await assertFails(getDocs(collection(as.anonymous(), 'students')));
    await assertFails(setDoc(doc(as.anonymous(), 'students/x'), { full_name: 'X' }));
    await assertFails(deleteDoc(doc(as.anonymous(), 'sessions/s1')));
  });

  test('tai khoan Google chua co ho so chi doc duoc ho so (khong ton tai) cua chinh minh de app biet vai tro', async () => {
    await assertSucceeds(getDoc(doc(as.stranger(), 'teachers/nobody')));
    await assertSucceeds(getDoc(doc(as.stranger(), 'parents/nobody')));
    await assertFails(getDoc(doc(as.stranger(), 'students/an')));
    await assertFails(getDocs(collection(as.stranger(), 'classes')));
    await assertFails(getDoc(doc(as.stranger(), 'teachers/t1')));
  });
});

describe('giao vien', () => {
  test('doc du lieu cac man cua app giao vien', async () => {
    const db = as.teacher();
    await assertSucceeds(getDoc(doc(db, 'teachers/t1')));
    await assertSucceeds(getDocs(query(collection(db, 'classes'), where('teacher_id', '==', 't1'))));
    await assertSucceeds(getDocs(query(collection(db, 'classes'), where(documentId(), 'in', ['c1', 'c2']))));
    await assertSucceeds(getDocs(query(collection(db, 'sessions'), where('teacher_id', '==', 't1'))));
    await assertSucceeds(getDocs(query(collection(db, 'sessions'), where('class_id', '==', 'c1'), where('teacher_id', '==', 't1'))));
    await assertSucceeds(getDocs(query(collection(db, 'students'), where(documentId(), 'in', ['an', 'chi']))));
    await assertSucceeds(getDoc(doc(db, 'parents/p1')));
    await assertSucceeds(getDocs(query(collection(db, 'parents'), where('email', '==', 'mai@gmail.com'))));
    await assertSucceeds(getDoc(doc(db, 'cameras/cam-1')));
    await assertSucceeds(getDoc(doc(db, 'students/an/reports/s1')));
    await assertSucceeds(getDocs(collection(db, 'students/an/reports')));  // thong ke chuyen can trong ho so
    await assertSucceeds(getDoc(doc(db, 'session_seats/s1')));
  });

  test('ban truc tiep: chi giao vien cua tiet doc, khong ai ghi', async () => {
    const db = as.teacher();
    await assertSucceeds(getDoc(doc(db, 'session_live/s1')));
    await assertSucceeds(getDoc(doc(db, 'session_live/chua_co')));  // app nghe truoc khi tiet co ket qua
    await assertFails(getDoc(doc(db, 'session_live/s2')));
    await assertFails(setDoc(doc(db, 'session_live/s1'), { seats: {} }, { merge: true }));
    await assertFails(getDoc(doc(as.parent(), 'session_live/s1')));
  });

  test('luu diem danh va ghi chu tiet cua minh, khong doi trang thai hay tiet cua nguoi khac', async () => {
    const db = as.teacher();
    // Nhu SessionDetailController.saveChanges: map ghe, so co mat, roi ban cua phu huynh theo nhom 5 hoc sinh
    const save = writeBatch(db);
    save.set(doc(db, 'session_seats/s1'), {
      monitored_students: { S01: { student_id: 'an', is_present: false, is_attention: false, note: 'Vang' } },
      updated_at: serverTimestamp(),
    }, { merge: true });
    save.update(doc(db, 'sessions/s1'), { present_student: 1 });
    await assertSucceeds(save.commit());
    const records = writeBatch(db);
    for (const student of ['an', 'binh', 'chi', 'dung', 'em']) {
      records.set(doc(db, `students/${student}/reports/s1`), {
        session_id: 's1', class_id: 'c1', is_present: false, is_attention: false, note: 'Vang', updated_at: serverTimestamp(),
      }, { merge: true });
    }
    await assertSucceeds(records.commit());  // sua ban da co (an, chi) va tao ban moi
    await assertSucceeds(updateDoc(doc(db, 'sessions/s1'), { note: 'Lop on' }));
    // map ghe khong duoc quay lai document tiet (phu huynh doc duoc document tiet)
    await assertFails(updateDoc(doc(db, 'sessions/s1'), { 'monitored_students.S01.is_present': false }));
    await assertFails(updateDoc(doc(db, 'sessions/s1'), { students: [] }));
    // hoc sinh khong co trong tiet, va giao vien khong tu them hoc sinh vao tiet
    const record = { session_id: 's1', class_id: 'c1', is_present: false, note: 'Vang' };
    await assertFails(setDoc(doc(db, 'students/giang/reports/s1'), record));
    await assertFails(setDoc(doc(db, 'session_seats/s1'), { student_ids: ['an', 'giang'] }, { merge: true }));
    // diem camera, muc va canh bao chi job bao cao ghi; ban cua tiet khac, hoac sai session_id
    await assertFails(setDoc(doc(db, 'students/an/reports/s1'), { avg_concentration: 100 }, { merge: true }));
    await assertFails(setDoc(doc(db, 'students/an/reports/s1'), { attention_score: 100 }, { merge: true }));
    await assertFails(setDoc(doc(db, 'students/an/reports/s3'), { session_id: 's3', is_present: true }));
    await assertFails(setDoc(doc(db, 'students/em/reports/s1'), { session_id: 's2', is_present: true }, { merge: true }));
    await assertFails(setDoc(doc(db, 'students/binh/reports/s1'), { session_id: 's2' }, { merge: true }));
    await assertFails(setDoc(doc(db, 'students/an/reports/s1'), { is_present: true }));  // xoa diem job da ghi
    await assertFails(setDoc(doc(db, 'students/an/reports/s2'), { session_id: 's2', is_present: true }));
    await assertFails(setDoc(doc(db, 'session_seats/s2'), { monitored_students: {} }));
    await assertFails(setDoc(doc(db, 'session_seats/s1'), { class_id: 'c2' }, { merge: true }));
    await assertFails(deleteDoc(doc(db, 'session_seats/s1')));
    await assertFails(updateDoc(doc(db, 'sessions/s1'), { status: 'running' }));
    await assertFails(updateDoc(doc(db, 'sessions/s1'), { teacher_id: 't2' }));
    await assertFails(updateDoc(doc(db, 'sessions/s2'), { note: 'khong phai tiet cua toi' }));
    await assertFails(setDoc(doc(db, 'sessions/s3'), { class_id: 'c1', teacher_id: 't1' }));
    await assertFails(deleteDoc(doc(db, 'sessions/s1')));
  });

  test('giao vien chu nhiem sua so do cho ngoi, khong sua thong tin khac cua lop', async () => {
    const db = as.teacher();
    await assertSucceeds(updateDoc(doc(db, 'classes/c1'), { seat_map: { S01: { student_id: 'chi' } } }));
    await assertFails(updateDoc(doc(db, 'classes/c1'), { class_name: 'Doi ten' }));
    await assertFails(updateDoc(doc(db, 'classes/c2'), { seat_map: {} }));
  });

  test('du lieu chi web admin dung thi app khong doc, khong ghi', async () => {
    const db = as.teacher();
    for (const path of ['admins/admin1', 'class_members/m1', 'seat_regions/cam-1']) {
      await assertFails(getDoc(doc(db, path)));
    }
    await assertFails(setDoc(doc(db, 'students/an'), { full_name: 'Sua ten' }));
    await assertFails(setDoc(doc(db, 'teachers/t1'), { name: 'Tu nang quyen', is_active: true }));
  });

  test('tai khoan giao vien bi khoa (is_active false) khong doc duoc gi', async () => {
    await assertFails(getDoc(doc(as.lockedTeacher(), 'students/an')));
    await assertFails(getDocs(query(collection(as.lockedTeacher(), 'sessions'), where('teacher_id', '==', 't3'))));
  });
});

describe('phu huynh', () => {
  test('tim con theo parent_id va theo parent_email da xac minh, khong thay con nguoi khac', async () => {
    const db = as.parent();
    await assertSucceeds(getDocs(query(collection(db, 'students'), where('parent_id', '==', 'p1'))));
    await assertSucceeds(getDocs(query(collection(db, 'students'), where('parent_email', '==', 'mai@gmail.com'))));
    await assertSucceeds(getDoc(doc(db, 'students/an')));
    await assertSucceeds(getDoc(doc(db, 'students/binh')));
    await assertFails(getDoc(doc(db, 'students/chi')));
    await assertFails(getDocs(collection(db, 'students')));
    await assertFails(getDocs(query(collection(db, 'students'), where('parent_id', '==', 'p2'))));
    await assertFails(getDoc(doc(as.unverifiedParent(), 'students/binh')));
  });

  test('doc ho so cua minh, lop, tiet va ten giao vien cho cac man phu huynh', async () => {
    const db = as.parent();
    await assertSucceeds(getDoc(doc(db, 'parents/p1')));
    await assertFails(getDoc(doc(db, 'parents/p2')));
    await assertSucceeds(getDocs(collection(db, 'classes')));
    await assertSucceeds(getDocs(query(collection(db, 'sessions'), where('class_id', 'in', ['c1']))));
    await assertSucceeds(getDoc(doc(db, 'teachers/t1')));
    await assertSucceeds(getDoc(doc(db, 'students/an/reports/s1')));
    await assertSucceeds(getDocs(collection(db, 'students/an/reports')));  // cac man phu huynh doc ban cua con
    await assertSucceeds(getDocs(collection(db, 'students/binh/reports')));
    await assertFails(getDoc(doc(db, 'students/chi/reports/s1')));
    await assertFails(getDocs(collection(db, 'students/chi/reports')));
    await assertFails(getDoc(doc(db, 'cameras/cam-1')));
    await assertFails(getDocs(collection(db, 'parents')));
  });

  test('khong doc duoc diem danh, diem va ghi chu cua ban cung lop', async () => {
    const db = as.parent();
    await assertFails(getDoc(doc(db, 'session_seats/s1')));
    await assertFails(getDocs(collection(db, 'session_seats')));
    await assertFails(getDoc(doc(db, 'session_results/s1')));
    const lesson = await getDoc(doc(db, 'sessions/s1'));  // lich hoc van doc duoc, khong con map ghe
    assert.equal(lesson.data().monitored_students, undefined);
  });

  test('phu huynh khong ghi duoc gi', async () => {
    const db = as.parent();
    await assertFails(setDoc(doc(db, 'students/an/reports/s1'), { note: 'Sua ghi chu' }, { merge: true }));
    await assertFails(setDoc(doc(db, 'session_seats/s1'), { monitored_students: {} }));
    await assertFails(updateDoc(doc(db, 'sessions/s1'), { 'monitored_students.S01.is_present': true }));
    await assertFails(updateDoc(doc(db, 'students/an'), { parent_id: 'p1' }));
    await assertFails(updateDoc(doc(db, 'students/chi'), { parent_id: 'p1' }));
    await assertFails(setDoc(doc(db, 'parents/p1'), { name: 'Mai', is_active: true }));
    await assertFails(updateDoc(doc(db, 'classes/c1'), { seat_map: {} }));
  });
});
