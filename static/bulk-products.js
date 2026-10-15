(() => {
  const config = JSON.parse(document.getElementById('bulk-config').textContent);
  const form = document.getElementById('bulk-form');
  const categorySelect = document.getElementById('bulk-category');
  const container = document.getElementById('product-groups');
  const status = document.getElementById('bulk-status');
  const fields = document.getElementById('bulk-fields');
  let nextId = 1;
  let groups = [{key: 'g0', images: []}];
  let submitting = false;
  const selectedCategory = () => config.categories.find(c => String(c.id) === categorySelect.value);
  const allImages = () => groups.flatMap(g => g.images);
  const notify = (message, error = false) => { status.textContent = message; status.hidden = false; status.classList.toggle('error', error); };
  const el = (tag, text, className) => { const node = document.createElement(tag); if (text) node.textContent = text; if (className) node.className = className; return node; };
  const button = (text, action, className = 'secondary') => { const node = el('button', text, className); node.type = 'button'; node.addEventListener('click', action); return node; };
  const titleFor = index => { const c = selectedCategory(); return c ? `${c.title} ${c.prefix}${String(c.next_number + index).padStart(3, '0')}` : `Sản phẩm ${index + 1}`; };
  function addFiles(group, files) {
    if (group.images.length + files.length > 10) return notify('Mỗi sản phẩm tối đa 10 ảnh. Hãy chia ảnh thành nhóm khác.', true);
    if (files.some(f => !/\.(jpe?g|png|webp)$/i.test(f.name) || !f.size || f.size > 8 * 1024 * 1024)) return notify('Chỉ nhận ảnh JPG, PNG, WebP có dung lượng tối đa 8 MB/ảnh.', true);
    const total = [...allImages().map(i => i.file), ...files].reduce((n, f) => n + f.size, 0);
    if (total > 79 * 1024 * 1024) return notify('Lô ảnh quá lớn. Hãy chia nhỏ để tổng dữ liệu tải lên dưới 80 MB.', true);
    group.images.push(...files.map(file => ({file, url: URL.createObjectURL(file)})));
    status.hidden = true;
    render();
  }
  function render() {
    container.replaceChildren();
    groups.forEach((group, index) => {
      const section = el('section', '', 'product-group');
      const heading = el('div', '', 'group-header');
      const title = el('div'); const h3 = el('h3', titleFor(index)); h3.id = `title-${group.key}`;
      section.setAttribute('aria-labelledby', h3.id);
      title.append(h3, el('p', `Nhóm ${index + 1} · ${group.images.length}/10 ảnh`));
      heading.append(title, button('Xóa nhóm', () => {
        if (group.images.length && !confirm('Xóa nhóm này cùng các ảnh đã chọn? Ảnh gốc trên máy vẫn được giữ.')) return;
        group.images.forEach(i => URL.revokeObjectURL(i.url));
        groups = groups.filter(g => g !== group); if (!groups.length) groups.push({key: `g${nextId++}`, images: []}); render();
      }, 'remove-group'));
      section.append(heading);
      if (!group.images.length) section.append(el('p', 'Chọn các ảnh của cùng một sản phẩm, hoặc chuyển ảnh từ nhóm khác sang.', 'empty-group'));
      const list = el('div', '', 'image-list');
      group.images.forEach((image, imageIndex) => {
        const card = el('div', '', 'image-item'); const img = el('img'); img.src = image.url; img.alt = `Ảnh ${imageIndex + 1} của nhóm ${index + 1}`;
        card.append(img, el('p', image.file.name));
        const actions = el('div', '', 'image-actions');
        if (imageIndex === 0) actions.append(el('span', 'Ảnh đại diện', 'cover-tag'));
        else actions.append(button('Làm đại diện', () => { group.images.splice(imageIndex, 1); group.images.unshift(image); render(); }));
        actions.append(button('Bỏ ảnh', () => { group.images.splice(imageIndex, 1); URL.revokeObjectURL(image.url); render(); }, 'remove-image'));
        card.append(actions);
        const move = el('select'); move.id = `move-${group.key}-${imageIndex}`;
        groups.forEach((destination, destinationIndex) => { const option = el('option', `Nhóm ${destinationIndex + 1}`); option.value = destination.key; option.selected = destination === group; move.append(option); });
        move.addEventListener('change', () => {
          const destination = groups.find(g => g.key === move.value);
          if (destination.images.length >= 10) { move.value = group.key; return notify('Nhóm đích đã đủ 10 ảnh.', true); }
          group.images.splice(imageIndex, 1); destination.images.push(image); render();
        });
        const label = el('label', 'Chuyển ảnh đến'); label.htmlFor = move.id; card.append(label, move); list.append(card);
      });
      section.append(list);
      const upload = el('div', '', 'group-upload'); const input = el('input'); input.type = 'file'; input.multiple = true; input.accept = 'image/jpeg,image/png,image/webp'; input.id = `files-${group.key}`;
      const label = el('label', 'Thêm ảnh vào nhóm này'); label.htmlFor = input.id;
      input.addEventListener('change', () => { addFiles(group, [...input.files]); input.value = ''; });
      upload.append(label, input); section.append(upload); container.append(section);
    });
    const c = selectedCategory();
    document.getElementById('numbering-hint').textContent = c ? `Tên dự kiến bắt đầu: ${titleFor(0)}` : 'Chọn danh mục để xem tên và số tiếp theo.';
    const images = allImages();
    document.getElementById('batch-summary').textContent = `${groups.length} nhóm sản phẩm · ${images.length} ảnh · ${(images.reduce((n, i) => n + i.file.size, 0) / 1024 / 1024).toFixed(1)} MB`;
  }
  document.getElementById('add-group').addEventListener('click', () => {
    if (groups.length >= 30) return notify('Mỗi lô tối đa 30 sản phẩm.', true);
    groups.push({key: `g${nextId++}`, images: []}); render();
  });
  categorySelect.addEventListener('change', render);
  form.addEventListener('submit', async event => {
    event.preventDefault();
    if (submitting) return;
    if (!selectedCategory()) return notify('Hãy chọn danh mục.', true);
    const empty = groups.findIndex(g => !g.images.length);
    if (empty >= 0) return notify(`Nhóm ${empty + 1} chưa có ảnh. Hãy thêm ảnh hoặc xóa nhóm trống.`, true);
    const data = new FormData(); data.append('category_id', categorySelect.value); data.append('groups', JSON.stringify(groups.map(g => ({key:g.key}))));
    groups.forEach(g => g.images.forEach(i => data.append(g.key, i.file)));
    submitting = true; fields.disabled = true; notify('Đang tải ảnh và lưu sản phẩm. Vui lòng giữ trang này mở…');
    try {
      const response = await fetch(form.action, {method:'POST',headers:{'X-CSRF-Token':config.csrf},body:data});
      const result = await response.json().catch(() => ({error: 'Máy chủ không trả về kết quả lưu. Hãy kiểm tra danh sách quản lý trước khi thử lại.'}));
      if (!response.ok || !result.products) throw new Error(result.error || 'Chưa thể lưu sản phẩm.');
      selectedCategory().next_number = result.next_number;
      allImages().forEach(i => URL.revokeObjectURL(i.url)); groups = [{key:`g${nextId++}`,images:[]}]; render();
      notify(`${result.message}\n${result.products.map(p => `${p.name} (${p.images} ảnh)`).join('\n')}`);
      status.scrollIntoView({block:'start',behavior:'smooth'});
    } catch (error) { notify(error instanceof TypeError ? 'Mất kết nối khi lưu. Hãy kiểm tra danh sách sản phẩm trước khi thử lại để tránh thêm trùng.' : error.message, true); }
    finally { submitting = false; fields.disabled = false; }
  });
  window.addEventListener('beforeunload', event => { if (allImages().length || submitting) { event.preventDefault(); event.returnValue = ''; } });
  render();
})();
