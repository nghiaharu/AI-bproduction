// Trang nhân viên: hồ sơ thông tin của từng phiếu đã gửi và cổng duyệt 01 (Chặng A của quy trình làm video).
// Nhân viên xác nhận từng câu trả lời với khách, gửi duyệt (máy chủ chốt một bản không đổi kèm mã băm),
// người phụ trách duyệt, yêu cầu sửa hoặc từ chối, rồi tải thư mục giai đoạn 01 (ZIP) cho bước viết kịch bản.
// Máy chủ kiểm lại mọi việc (ho_so.py, may_chu.py); ở đây chỉ hiện và gửi yêu cầu. nhan-vien.js gọi BPHoSo.gan cho từng phiếu.
(() => {
  "use strict";
  const NV = () => window.BPNhanVien;
  const tao = (the, lop, chu) => { const e = document.createElement(the); if (lop) e.className = lop; if (chu != null) e.textContent = chu; return e; };
  const nut = (chu, lop = "nut nho") => { const b = tao("button", lop, chu); b.type = "button"; return b; };
  const LOP = { "": "chua", "dang-soan": "soan", "cho-duyet": "cho", "da-duyet": "duyet", "can-sua": "sua", "tu-choi": "tu-choi" };
  const TEN = { "": "Chưa lập", "dang-soan": "Đang soạn", "cho-duyet": "Chờ duyệt", "da-duyet": "Đã duyệt", "can-sua": "Cần sửa", "tu-choi": "Từ chối" };
  const dangMo = new Set();   // mã phiếu đang mở hồ sơ: giữ nguyên khi danh sách vẽ lại
  let soKhu = 0;

  // Nhãn trạng thái hồ sơ trên dòng phiếu trong danh sách (chỉ phiếu đã gửi, chưa xóa).
  function nhan(e, p) {
    const co = !!p.gui_luc && !p.xoa_luc;
    e.hidden = !co;
    if (!co) return;
    e.className = `hs-nhan ${LOP[p.ho_so || ""] || "chua"}`;
    e.textContent = `Hồ sơ: ${(TEN[p.ho_so || ""] || "").toLowerCase()}`;
  }

  // Dòng tổng trên danh sách: số hồ sơ theo trạng thái, bấm để lọc.
  function tong(e, dem, oLoc, locLai) {
    if (!e) return;
    const muc = [["dang-soan", "đang soạn"], ["cho-duyet", "chờ duyệt"], ["da-duyet", "đã duyệt"], ["can-sua", "cần sửa"], ["tu-choi", "từ chối"]].filter(([ma]) => dem[ma]);
    e.hidden = !muc.length;
    e.replaceChildren(tao("span", "", "Hồ sơ thông tin:"), ...muc.map(([ma, ten]) => {
      const b = nut(`${dem[ma]} ${ten}`, "nut-chu"); b.setAttribute("aria-pressed", String(oLoc.value === ma));
      b.addEventListener("click", () => { oLoc.value = oLoc.value === ma ? "" : ma; locLai(); });
      return b;
    }));
  }

  async function taiGoi(ma, banChot) {
    let r;
    try { r = await fetch(`/api/nhan-vien/ho-so/${ma}/tai${banChot ? `?ban_chot=${encodeURIComponent(banChot)}` : ""}`, { cache: "no-store", credentials: "same-origin" }); }
    catch { throw new Error("Chưa kết nối được máy chủ. Anh chị vui lòng kiểm tra mạng rồi thử lại."); }
    if (!r.ok) { let du = {}; try { du = await r.json(); } catch { /* không có nội dung */ } const loi = new Error(du.loi?.thong_bao || "Chưa tải được thư mục hồ sơ."); loi.ma = r.status; throw loi; }
    const ten = /filename="([^"]+)"/.exec(r.headers.get("Content-Disposition") || "")?.[1] || "ho-so.zip";
    const url = URL.createObjectURL(await r.blob()), a = tao("a");
    a.href = url; a.download = ten; document.body.append(a); a.click(); a.remove();
    setTimeout(() => URL.revokeObjectURL(url), 30000);
  }

  function gan(p, ct, nhanDs) {
    if (!p.gui_luc || p.xoa_luc || !NV()) return;
    const { goi, hoiTaiCho, tenNhanVien, ngayGio } = NV();
    const khu = tao("section", "hs"), dau = tao("div", "hs-dau"), id = `hs-${++soKhu}`;
    const tieuDe = tao("h4", "", "Hồ sơ thông tin"), nhanTt = tao("span"), mo = nut("Mở hồ sơ", "nut nho nut-phu"), than = tao("div", "hs-than");
    tieuDe.id = `${id}-td`; khu.setAttribute("aria-labelledby", tieuDe.id); than.id = `${id}-than`; than.hidden = true;
    mo.setAttribute("aria-expanded", "false"); mo.setAttribute("aria-controls", than.id);
    const veNhan = tt => { p.ho_so = tt; nhan(nhanTt, p); if (nhanDs) nhan(nhanDs, p); };
    nhan(nhanTt, p);
    const chuDau = tao("div"); chuDau.append(tieuDe, tao("p", "ghi-chu", "Xác nhận câu trả lời với khách, gửi duyệt, rồi tải thư mục giai đoạn 01 cho bước viết kịch bản."));
    dau.append(chuDau, nhanTt, mo); khu.append(dau, than);
    let hs = null, dangGui = false;

    const baoLoi = (chu, loi = true) => { const e = than.querySelector(".hs-bao"); if (!e) return; e.textContent = chu; e.classList.toggle("loi", loi); e.hidden = !chu; if (chu) e.scrollIntoView({ block: "nearest" }); };
    // Tên nhân viên: nhớ trên máy này; chưa có thì hỏi một lần.
    async function layTen(sauNut, chu) {
      const ten = tenNhanVien.lay();
      if (ten) return ten;
      const tl = await hoiTaiCho(sauNut, { chu, dongY: "Tiếp tục", truong: [{ nhan: "Tên anh chị (ghi vào hồ sơ)", toiDa: 60, goiY: "Tên nhân viên", batBuoc: true }] });
      if (!tl) return null;
      tenNhanVien.luu(tl[0]); return tl[0];
    }
    // Gửi một việc lên máy chủ rồi vẽ lại hồ sơ theo kết quả. taiLaiDs: tải lại cả danh sách (trạng thái, lịch sử, số liệu đổi).
    async function lam(viec, thanGui, { taiLaiDs = false, xong = "", tieuDiem = "" } = {}) {
      if (dangGui) return false;
      dangGui = true; than.setAttribute("aria-busy", "true"); baoLoi("");
      try {
        hs = await goi(`/api/nhan-vien/ho-so/${p.id}/${viec}`, { method: "POST", body: JSON.stringify(thanGui) });
        veNhan(hs.da_lap ? hs.trang_thai : ""); ve();
        (tieuDiem && than.querySelector(tieuDiem) || than.querySelector(".hs-tinh"))?.focus({ preventScroll: true });
        if (xong) baoLoi(xong, false);
        if (taiLaiDs) await NV().tai();
        return true;
      } catch (e) {
        if (e.ma === 401) { await NV().tai(); return false; }
        if (e.ma === 409) { try { hs = await goi(`/api/nhan-vien/ho-so/${p.id}`); veNhan(hs.da_lap ? hs.trang_thai : ""); ve(); } catch { /* giữ bản đang hiện */ } }
        baoLoi(e.message); return false;
      } finally { dangGui = false; than.removeAttribute("aria-busy"); }
    }

    // Tải gói ZIP: bản chốt có mã banChot, để trống là bản hiện hành (chưa có bản chốt hiện hành thì là bản nháp).
    async function taiVe(nutBam, banChot) {
      nutBam.disabled = true; baoLoi("");
      try { await taiGoi(p.id, banChot); }
      catch (e) { if (e.ma === 401) await NV().tai(); else baoLoi(e.message); }
      finally { nutBam.disabled = false; }
    }

    function veCau(c) {
      const li = tao("li", `hs-cau ${c.tt || "chua"}`), so = tao("span", "hs-so", c.hien ? String(c.hien) : "–"), noi = tao("div", "hs-noi");
      li.dataset.so = c.so; const veDay = `[data-so="${c.so}"] button`;
      const tt = tao("span", `hs-tt ${c.tt || "chua"}`, c.tt === "xac-nhan" ? "Đã xác nhận" : c.tt === "can-hoi" ? "Cần hỏi lại" : c.bat_buoc ? "Chưa xác nhận" : "Không bắt buộc");
      noi.append(tao("p", "hs-hoi", c.cau + (c.hien ? "" : " (câu đã bỏ khỏi bộ)")), tao("p", `hs-dap${c.tra_loi ? "" : " trong"}`, c.tra_loi || (c.bat_buoc ? "Khách chưa trả lời" : "Khách bỏ trống")));
      if (c.tra_loi && c.thieu) noi.append(tao("p", "hs-phu", "Còn ô bắt buộc chưa điền."));
      if (c.ghi_chu) noi.append(tao("p", "hs-ghi", `${c.tt === "can-hoi" ? "Cần hỏi" : "Nhân viên ghi"}: ${c.ghi_chu}`));
      if (c.tt) noi.append(tao("p", "hs-phu", `${c.nguoi} · ${ngayGio(c.luc)}`));
      const hang = tao("div", "hs-nut"), ten = `câu ${c.hien || c.so}`;
      const xn = nut(c.tt === "xac-nhan" ? "Sửa ghi chú" : "Xác nhận", "nut-chu"), hoi = nut("Cần hỏi lại", "nut-chu"), bo = nut(c.tt === "can-hoi" ? "Bỏ đánh dấu" : "Bỏ xác nhận", "nut-chu");
      xn.setAttribute("aria-label", `${xn.textContent} ${ten}`); hoi.setAttribute("aria-label", `Đánh dấu ${ten} cần hỏi lại khách`); bo.setAttribute("aria-label", `${bo.textContent} ${ten}`);
      xn.addEventListener("click", async () => {
        const canGhi = c.tt === "xac-nhan" || c.thieu || !c.tra_loi;       // câu thiếu câu trả lời: phải ghi điều đã hỏi được
        let nguoi = tenNhanVien.lay(), ghiChu = "";
        if (canGhi || !nguoi) {
          const tl = await hoiTaiCho(xn, { chu: canGhi && c.tt !== "xac-nhan" ? `Khách chưa trả lời đủ ${ten}. Ghi câu trả lời anh chị đã hỏi được rồi xác nhận.` : `Xác nhận ${ten}?`,
            dongY: "Xác nhận", truong: [{ nhan: "Người xác nhận", giaTri: nguoi, toiDa: 60, goiY: "Tên nhân viên", batBuoc: true },
              { nhan: canGhi && c.tt !== "xac-nhan" ? "Câu trả lời đã hỏi được" : "Ghi chú hoặc bổ sung (không bắt buộc)", dai: true, toiDa: 500, giaTri: c.tt === "xac-nhan" ? c.ghi_chu : "", goiY: "Ví dụ: khách xác nhận qua Zalo, cần 3 video", batBuoc: canGhi && c.tt !== "xac-nhan" }] });
          if (!tl) return;
          [nguoi, ghiChu] = tl; tenNhanVien.luu(nguoi);
        }
        await lam("xac-nhan", { phien_ban: hs.phien_ban, cau: [c.so], tt: "xac-nhan", nguoi, ghi_chu: ghiChu }, { tieuDiem: veDay });
      });
      hoi.addEventListener("click", async () => {
        const tl = await hoiTaiCho(hoi, { chu: `Đánh dấu ${ten} cần hỏi lại khách? Hồ sơ chưa gửi duyệt được cho tới khi hỏi xong.`, dongY: "Đánh dấu cần hỏi lại",
          truong: [{ nhan: "Người ghi", giaTri: tenNhanVien.lay(), toiDa: 60, goiY: "Tên nhân viên", batBuoc: true },
            { nhan: "Điều cần hỏi lại", dai: true, toiDa: 500, giaTri: c.tt === "can-hoi" ? c.ghi_chu : "", goiY: "Ví dụ: khách ghi 2 hạn khác nhau, cần chốt một ngày", batBuoc: true }] });
        if (!tl) return;
        tenNhanVien.luu(tl[0]);
        await lam("xac-nhan", { phien_ban: hs.phien_ban, cau: [c.so], tt: "can-hoi", nguoi: tl[0], ghi_chu: tl[1] }, { tieuDiem: veDay });
      });
      bo.addEventListener("click", () => lam("xac-nhan", { phien_ban: hs.phien_ban, cau: [c.so], tt: "bo" }, { tieuDiem: veDay }));
      hang.append(xn, hoi); if (c.tt) hang.append(bo);
      li.append(so, noi, tt, hang); return li;
    }

    function veBanChot(c, i) {
      const li = tao("li", c.hien_hanh ? "hien-hanh" : "cu"), dong = tao("p", "hs-chot-dau");
      const qd = c.quyet_dinh[c.quyet_dinh.length - 1];
      dong.append(tao("b", "", `Phiên bản ${c.phien_ban}`), tao("span", "", ` · gửi duyệt ${ngayGio(c.tao_luc)} · ${c.nguoi}`));
      const nhanBan = tao("span", `hs-tt ${!c.hien_hanh ? "chua" : qd ? (qd.quyet_dinh === "duyet" ? "xac-nhan" : "can-hoi") : "cho"}`,
        !c.hien_hanh ? "Bản cũ" : qd ? TEN[{ duyet: "da-duyet", "can-sua": "can-sua", "tu-choi": "tu-choi" }[qd.quyet_dinh]] : "Chờ duyệt");
      const ma = tao("code", "hs-bam", c.bam.slice(0, 16) + "…"); ma.title = `Mã băm SHA-256 của bản chốt: ${c.bam}`;
      li.append(dong, nhanBan, ma);
      if (c.ghi_chu) li.append(tao("p", "hs-ghi", `Ghi chú khi gửi: ${c.ghi_chu}`));
      c.quyet_dinh.forEach(q => li.append(tao("p", "hs-ghi", `${q.ten} · ${q.nguoi} · ${ngayGio(q.luc)}${q.ghi_chu ? `: ${q.ghi_chu}` : ""}`)));
      const tai = nut("Tải bản này (ZIP)", "nut-chu");
      tai.setAttribute("aria-label", `Tải bản chốt phiên bản ${c.phien_ban} (ZIP)`);
      tai.addEventListener("click", () => taiVe(tai, c.id));
      li.append(tai); return li;
    }

    // Link riêng để khách xem lại thông tin và trả lời "đúng" hoặc "cần sửa" (trang /xac-nhan/<mã>).
    function veKhach() {
      const khu = tao("div", "hs-khach"), k = hs.khach, l = hs.link_khach;
      khu.append(tao("h5", "", "Khách xem lại"));
      if (k) {
        const tl = tao("p", `hs-khach-tl ${k.ket_qua === "dung" ? "dung" : "sua"}`);
        tl.append(tao("b", "", k.ket_qua === "dung" ? "Khách xác nhận thông tin đúng" : "Khách báo cần sửa"), ` · ${ngayGio(k.luc)}${k.gop_y ? `: ${k.gop_y}` : ""}`);
        khu.append(tl);
        if (!k.khop) khu.append(tao("p", "ghi-chu", "Hồ sơ đã đổi sau câu trả lời này của khách. Muốn khách xem bản mới thì tạo link mới."));
      }
      if (l) {
        const hang = tao("div", "hs-link"), o = tao("input"), chep = nut("Chép link"), thu = nut("Thu hồi link", "nut-chu");
        o.type = "text"; o.readOnly = true; o.value = new URL(l.duong_dan, location.origin).href; o.setAttribute("aria-label", "Link khách xem lại");
        chep.addEventListener("click", async () => {
          try { await navigator.clipboard.writeText(o.value); chep.textContent = "Đã chép"; setTimeout(() => { chep.textContent = "Chép link"; }, 2000); }
          catch { o.focus(); o.select(); }
        });
        thu.addEventListener("click", async () => {
          if (!await hoiTaiCho(thu, { chu: "Thu hồi link này? Khách mở link sẽ thấy báo link không còn hiệu lực.", dongY: "Thu hồi link", nguyHiem: true })) return;
          await lam("link-khach/thu-hoi", { nguoi: tenNhanVien.lay() }, { taiLaiDs: true });
        });
        hang.append(o, chep, thu);
        khu.append(hang, tao("p", "ghi-chu", `Tạo lúc ${ngayGio(l.tao_luc)} · ${l.nguoi} · dùng được đến ${ngayGio(l.het_han)} · ${l.da_tra_loi ? "khách đã trả lời trên link này" : "khách chưa trả lời"}`));
      } else if (!k) khu.append(tao("p", "ghi-chu", "Gửi khách một link riêng để khách tự xem lại thông tin và bấm xác nhận. Không bắt buộc: anh chị vẫn có thể xác nhận với khách qua điện thoại, Zalo."));
      const taoLink = nut(l ? "Tạo link mới" : "Tạo link cho khách xem lại", l ? "nut-chu" : "nut nho nut-phu"), hangTao = tao("div", "hang-nut hs-viec");
      taoLink.addEventListener("click", async () => {
        const tl = await hoiTaiCho(taoLink, { chu: `Tạo link cho khách xem lại? Khách sẽ thấy câu trả lời của họ, phần anh chị ghi thêm khi xác nhận và điều anh chị ghi cần hỏi lại. Link dùng được 14 ngày${l ? "; link đang dùng sẽ hết hiệu lực" : ""}.`,
          dongY: "Tạo link", truong: [{ nhan: "Người tạo link", giaTri: tenNhanVien.lay(), toiDa: 60, goiY: "Tên nhân viên", batBuoc: true }] });
        if (!tl) return;
        tenNhanVien.luu(tl[0]);
        await lam("link-khach", { nguoi: tl[0] }, { taiLaiDs: true });
      });
      hangTao.append(taoLink); khu.append(hangTao);
      return khu;
    }

    function ve() {
      const d = hs.dem, chot = hs.ban_chot[0], qd = chot?.quyet_dinh[chot.quyet_dinh.length - 1], tt = hs.trang_thai;
      const moTa = tt === "cho-duyet" ? "Đang chờ người phụ trách duyệt. Sửa xác nhận lúc này thì phải gửi duyệt lại."
        : tt === "da-duyet" ? "Đã duyệt. Tải thư mục giai đoạn 01 để chuyển sang bước viết kịch bản. Sửa xác nhận thì bản đã duyệt thành bản cũ và phải gửi duyệt lại."
        : tt === "can-sua" ? `Người duyệt yêu cầu sửa${qd?.ghi_chu ? `: ${qd.ghi_chu}` : "."} Sửa xong thì gửi duyệt lại.`
        : tt === "tu-choi" ? `Hồ sơ đã bị từ chối${qd?.ghi_chu ? `: ${qd.ghi_chu}` : "."}`
        : chot ? "Nội dung đã đổi sau bản chốt gần nhất. Bản đó thành bản cũ; gửi duyệt lại để có bản hiện hành."
        : hs.loai_yeu_cau === "tu-van-nhanh" ? "Khách mới gửi tư vấn nhanh. Hỏi thêm khách rồi ghi câu trả lời vào từng câu, hoặc gửi khách link phiếu chi tiết."
        : "Đối chiếu từng câu với khách rồi bấm Xác nhận. Đủ các câu bắt buộc thì gửi duyệt.";
      const tinh = tao("p", "hs-tinh"); tinh.tabIndex = -1; tinh.append(tao("b", "", `${hs.ma_ho_so} · phiên bản ${hs.phien_ban}`), tao("span", "", ` · ${d.da_xac_nhan}/${d.can} câu bắt buộc đã xác nhận${d.can_hoi ? ` · ${d.can_hoi} câu cần hỏi lại` : ""}`));
      const bao = tao("p", "nv-bao hs-bao"); bao.setAttribute("role", "status"); bao.hidden = true;
      const hang = tao("div", "hang-nut hs-viec");
      const coTheXn = hs.cau.filter(c => c.tra_loi && !c.thieu && !c.tt).length;
      if (coTheXn) {
        const tatCa = nut(`Xác nhận ${coTheXn} câu đã trả lời`, "nut nho nut-phu");
        tatCa.addEventListener("click", async () => {
          const tl = await hoiTaiCho(tatCa, { chu: `Xác nhận ${coTheXn} câu đã có câu trả lời? Chỉ làm khi anh chị đã đối chiếu các câu này với khách. Câu khách bỏ trống và câu đang cần hỏi lại không đổi.`,
            dongY: `Xác nhận ${coTheXn} câu`, truong: [{ nhan: "Người xác nhận", giaTri: tenNhanVien.lay(), toiDa: 60, goiY: "Tên nhân viên", batBuoc: true }] });
          if (!tl) return;
          tenNhanVien.luu(tl[0]);
          await lam("xac-nhan", { phien_ban: hs.phien_ban, tat_ca: true, tt: "xac-nhan", nguoi: tl[0] });
        });
        hang.append(tatCa);
      }
      if (tt !== "cho-duyet" && tt !== "da-duyet") {
        const gui = nut("Gửi duyệt"); gui.disabled = !hs.du_dieu_kien;
        if (!hs.du_dieu_kien) gui.title = `Còn ${hs.viec_con.length} việc trước khi gửi duyệt`;
        gui.addEventListener("click", async () => {
          const tl = await hoiTaiCho(gui, { chu: "Gửi hồ sơ này vào duyệt? Máy chủ chốt một bản không đổi kèm mã băm để người phụ trách duyệt.", dongY: "Gửi duyệt",
            truong: [{ nhan: "Người gửi duyệt", giaTri: tenNhanVien.lay(), toiDa: 60, goiY: "Tên nhân viên", batBuoc: true },
              { nhan: "Ghi chú cho người duyệt (không bắt buộc)", dai: true, toiDa: 500 }] });
          if (!tl) return;
          tenNhanVien.luu(tl[0]);
          await lam("gui-duyet", { phien_ban: hs.phien_ban, nguoi: tl[0], ghi_chu: tl[1] }, { taiLaiDs: true });
        });
        hang.append(gui);
      }
      if (tt === "cho-duyet" && chot) {
        [["duyet", "Duyệt", "nut nho", "Duyệt hồ sơ này? Sau khi duyệt, thư mục giai đoạn 01 được dùng cho bước viết kịch bản.", false],
         ["can-sua", "Yêu cầu sửa", "nut nho nut-phu", "Yêu cầu người soạn sửa hồ sơ? Ghi rõ cần sửa gì.", true],
         ["tu-choi", "Từ chối", "nut-chu nut-nguy-hiem", "Từ chối hồ sơ này? Ghi lý do để lưu lại.", true]].forEach(([ma, chu, lop, hoi, canLyDo]) => {
          const b = nut(chu, lop);
          b.addEventListener("click", async () => {
            const truong = [{ nhan: "Người quyết định", giaTri: tenNhanVien.lay(), toiDa: 60, goiY: "Tên người duyệt", batBuoc: true },
              { nhan: canLyDo ? "Lý do" : "Ghi chú (không bắt buộc)", dai: true, toiDa: 1000, batBuoc: canLyDo }];
            if (hs.can_ma_duyet) truong.push({ nhan: "Mã duyệt", kieu: "password", toiDa: 200, batBuoc: true });
            const tl = await hoiTaiCho(b, { chu: hoi, dongY: chu, nguyHiem: ma === "tu-choi", truong });
            if (!tl) return;
            tenNhanVien.luu(tl[0]);
            await lam("quyet-dinh", { ban_chot: chot.id, bam: chot.bam, quyet_dinh: ma, nguoi: tl[0], ghi_chu: tl[1], ma_duyet: tl[2] }, { taiLaiDs: true });
          });
          hang.append(b);
        });
      }
      const taiNut = chot?.hien_hanh ? nut("Tải thư mục giai đoạn 01 (ZIP)", tt === "da-duyet" ? "nut nho" : "nut-chu") : nut("Tải bản nháp (ZIP)", "nut-chu");
      taiNut.addEventListener("click", () => taiVe(taiNut, chot?.hien_hanh ? chot.id : ""));
      hang.append(taiNut);
      // Gửi sang Xưởng Dựng Phim: chỉ bản đã duyệt hiện hành, khi máy chủ đã được nối với Xưởng (XUONG_URL, XUONG_TOKEN).
      const lanGui = hs.xuong?.lan_gui, daGuiBanNay = lanGui && lanGui.phien_ban === hs.phien_ban;
      if (hs.xuong?.bat && tt === "da-duyet" && chot?.hien_hanh) {
        const guiXuong = nut(daGuiBanNay ? "Gửi lại sang Xưởng" : "Gửi sang Xưởng", daGuiBanNay ? "nut-chu" : "nut nho");
        guiXuong.addEventListener("click", async () => {
          const tl = await hoiTaiCho(guiXuong, { chu: daGuiBanNay
              ? "Bản này đã gửi sang Xưởng. Gửi lại thì Xưởng mở đúng dự án đã có, không tạo dự án mới."
              : "Gửi hồ sơ đã duyệt này sang Xưởng Dựng Phim? Xưởng mở một dự án mới với brief 17 mục và ảnh khách gửi.",
            dongY: "Gửi sang Xưởng", truong: [{ nhan: "Người gửi", giaTri: tenNhanVien.lay(), toiDa: 60, goiY: "Tên nhân viên", batBuoc: true }] });
          if (!tl) return;
          tenNhanVien.luu(tl[0]);
          await lam("gui-xuong", { nguoi: tl[0] }, { taiLaiDs: true, xong: "Đã gửi sang Xưởng Dựng Phim." });
        });
        hang.append(guiXuong);
      }
      const khoi = [tinh, tao("p", "ghi-chu hs-mo-ta", moTa), hang, bao];
      if (lanGui) {
        const dong = tao("p", "ghi-chu hs-xuong");
        dong.append(`Đã gửi sang Xưởng lúc ${ngayGio(lanGui.luc)} · ${lanGui.nguoi}${lanGui.phien_ban ? ` · phiên bản ${lanGui.phien_ban}` : ""}${daGuiBanNay ? "" : " (bản cũ)"}. `);
        if (lanGui.duong_dan) {
          const a = tao("a", "", "Mở dự án trong Xưởng ↗"); a.href = lanGui.duong_dan; a.target = "_blank"; a.rel = "noopener noreferrer";
          dong.append(a);
        }
        khoi.push(dong);
      }
      if (hs.viec_con.length && tt !== "tu-choi") {
        const viec = tao("details", "hs-con"), ds = tao("ul");
        viec.append(tao("summary", "", `Còn ${hs.viec_con.length} việc trước khi gửi duyệt`));
        hs.viec_con.forEach(v => ds.append(tao("li", "", v.ly_do)));
        viec.append(ds); khoi.push(viec);
      }
      khoi.push(veKhach());
      const dsCau = tao("ol", "hs-ds"); dsCau.setAttribute("aria-label", "Câu trả lời và tình trạng xác nhận");
      hs.cau.forEach(c => dsCau.append(veCau(c)));
      khoi.push(dsCau);
      if (hs.ban_chot.length) {
        const dsChot = tao("ol", "hs-chot");
        hs.ban_chot.forEach((c, i) => dsChot.append(veBanChot(c, i)));
        khoi.push(tao("h5", "hs-muc", "Các bản đã gửi duyệt"), dsChot);
      }
      khoi.push(tao("p", "ghi-chu hs-chu-thich", hs.can_ma_duyet
        ? "Tên người xác nhận, người duyệt là tên nhân viên tự ghi. Quyết định ở cổng duyệt cần mã duyệt."
        : "Tên người xác nhận, người duyệt là tên nhân viên tự ghi (trang nhân viên dùng mật khẩu chung)."));
      than.replaceChildren(...khoi);
    }

    async function moRa() {
      mo.setAttribute("aria-expanded", "true"); mo.textContent = "Thu gọn"; than.hidden = false; dangMo.add(p.id); ct.classList.add("hs-dang-mo");
      if (hs) return;
      than.replaceChildren(tao("p", "ghi-chu", "Đang tải hồ sơ…"));
      try { hs = await goi(`/api/nhan-vien/ho-so/${p.id}`); veNhan(hs.da_lap ? hs.trang_thai : ""); ve(); }
      catch (e) { if (e.ma === 401) return NV().tai(); than.replaceChildren(tao("p", "bao-loi", e.message)); }
    }
    mo.addEventListener("click", () => {
      if (mo.getAttribute("aria-expanded") === "true") { mo.setAttribute("aria-expanded", "false"); mo.textContent = "Mở hồ sơ"; than.hidden = true; dangMo.delete(p.id); ct.classList.remove("hs-dang-mo"); }
      else moRa();
    });
    ct.append(khu);
    if (dangMo.has(p.id)) moRa();
  }

  window.BPHoSo = { gan, nhan, tong };
})();
