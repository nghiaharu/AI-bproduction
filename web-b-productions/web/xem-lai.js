// Trang khách xem lại thông tin (/xac-nhan/<mã>): hiện câu trả lời của khách cùng phần studio ghi thêm,
// khách bấm "Thông tin đã đúng" hoặc ghi điều cần sửa. Mỗi link trả lời một lần; máy chủ kiểm lại mọi thứ.
(() => {
  "use strict";
  const $ = id => document.getElementById(id);
  const tao = (the, lop, chu) => { const e = document.createElement(the); if (lop) e.className = lop; if (chu != null) e.textContent = chu; return e; };
  const ma = location.pathname.split("/").filter(Boolean).pop() || "";
  // Giờ máy chủ ghi là giờ Việt Nam (năm-tháng-ngày giờ:phút:giây): chỉ đổi cách viết, không đổi múi giờ theo máy của khách.
  const ngayGio = chu => { const m = /^(\d{4})-(\d\d)-(\d\d) (\d\d):(\d\d)/.exec(String(chu)); return m ? `${m[4]}:${m[5]} ngày ${+m[3]}/${+m[2]}/${m[1]}` : String(chu); };

  async function goi(than) {
    let r;
    try { r = await fetch(`/api/xac-nhan/${encodeURIComponent(ma)}`, { cache: "no-store", method: than ? "POST" : "GET", headers: than ? { "Content-Type": "application/json" } : undefined, body: than ? JSON.stringify(than) : undefined }); }
    catch { throw new Error("Chưa kết nối được máy chủ. Quý khách hàng vui lòng kiểm tra mạng rồi thử lại."); }
    let du = {};
    try { du = await r.json(); } catch { /* không có nội dung */ }
    if (!r.ok) { const loi = new Error(du.loi?.thong_bao || "Chưa kết nối được máy chủ. Vui lòng thử lại sau."); loi.ma = r.status; throw loi; }
    return du;
  }

  function veXong(du, vuaGui) {
    const t = du.da_tra_loi, dung = t.ket_qua === "dung";
    $("xl-form").hidden = true; $("xl-xong").hidden = false; $("xl-xong").classList.toggle("can-sua", !dung);
    $("xl-xong-tieu-de").textContent = dung ? "Cảm ơn Quý khách hàng đã xác nhận" : "Chúng tôi đã nhận điều cần sửa";
    $("xl-xong-chu").textContent = dung
      ? `Chúng tôi đã ghi nhận Quý khách hàng xác nhận thông tin đúng lúc ${ngayGio(t.luc)} (giờ Việt Nam) và sẽ làm tiếp theo thông tin này.`
      : `Chúng tôi đã nhận nội dung dưới đây lúc ${ngayGio(t.luc)} (giờ Việt Nam). Nhân viên sẽ cập nhật và liên hệ lại với Quý khách hàng.`;
    $("xl-xong-gop-y").hidden = dung; $("xl-xong-gop-y").textContent = dung ? "" : t.gop_y;
    const lh = $("xl-xong-lien-he"); lh.replaceChildren("Cần trao đổi thêm, Quý khách hàng liên hệ ");
    if (du.lien_he_url) { const a = tao("a", "", du.lien_he); a.href = du.lien_he_url; lh.append(a, "."); } else lh.append(`${du.lien_he}.`);
    if (vuaGui) $("xl-xong-tieu-de").focus();
  }

  function ve(du) {
    $("xl-trang-thai").hidden = true; $("xl-noi-dung").hidden = false;
    $("xl-mo-dau").textContent = `${du.ten ? `Kính gửi ${du.ten}. ` : ""}Dưới đây là thông tin ${du.studio} đã ghi nhận từ phiếu “${du.loai}” Quý khách hàng gửi lúc ${ngayGio(du.gui_luc)} (giờ Việt Nam), cùng phần chúng tôi ghi thêm sau khi trao đổi. Xin Quý khách hàng xem lại rồi cho chúng tôi biết thông tin đã đúng chưa.`;
    $("xl-ds").replaceChildren(...du.cau.map(c => {
      const li = tao("li");
      li.append(tao("span", "xl-so", String(c.so)), tao("p", "xl-hoi", c.cau), tao("p", `xl-dap${c.tra_loi ? "" : " trong"}`, c.tra_loi || "Quý khách hàng chưa trả lời câu này trên phiếu."));
      if (c.ghi_them) { const p = tao("p", "xl-them"); p.append(tao("b", "", `${du.studio} ghi thêm: `), c.ghi_them); li.append(p); }
      if (c.can_hoi) { const p = tao("p", "xl-hoi-them"); p.append(tao("b", "", "Chúng tôi cần hỏi thêm: "), c.can_hoi); li.append(p); }
      return li;
    }));
    if (du.da_tra_loi) return veXong(du, false);
    $("xl-form").hidden = false;
    $("xl-han").textContent = `Link này dùng được đến ${ngayGio(du.het_han)} (giờ Việt Nam) và chỉ nhận một lần trả lời. Ai có link đều xem được thông tin trên, Quý khách hàng vui lòng không chuyển link cho người khác.`;
  }

  const baoLoi = chu => { const e = $("xl-bao-loi"); e.textContent = chu; e.hidden = !chu; };
  document.querySelectorAll('input[name="ket-qua"]').forEach(o => o.addEventListener("change", () => {
    const sua = document.querySelector('input[name="ket-qua"][value="can-sua"]').checked;
    $("xl-gop-y-hop").hidden = !sua; baoLoi("");
    if (sua) $("xl-gop-y").focus();
  }));
  $("xl-form").addEventListener("submit", async ev => {
    ev.preventDefault(); baoLoi("");
    const chon = document.querySelector('input[name="ket-qua"]:checked'), gopY = $("xl-gop-y").value.trim();
    if (!chon) { baoLoi("Quý khách hàng vui lòng chọn thông tin đã đúng hoặc có điều cần sửa."); document.querySelector('input[name="ket-qua"]').focus(); return; }
    if (chon.value === "can-sua" && !gopY) { baoLoi("Quý khách hàng vui lòng ghi điều cần sửa."); $("xl-gop-y").focus(); return; }
    const nut = $("xl-gui"); nut.disabled = true; nut.textContent = "Đang gửi…";
    try { veXong(await goi({ ket_qua: chon.value, gop_y: chon.value === "can-sua" ? gopY : "" }), true); }
    catch (e) { if (e.ma === 404) hetHieuLuc(e.message); else baoLoi(e.message); }
    finally { nut.disabled = false; nut.textContent = "Gửi trả lời"; }
  });

  function hetHieuLuc(chu) {
    $("xl-trang-thai").hidden = true; $("xl-noi-dung").hidden = true; $("xl-loi").hidden = false;
    $("xl-loi-chu").textContent = chu; $("xl-loi-tieu-de").focus();
  }

  (async () => {
    try { ve(await goi()); }
    catch (e) {
      if (e.ma === 404) return hetHieuLuc(e.message);
      $("xl-trang-thai").textContent = e.message;
    }
  })();
})();
