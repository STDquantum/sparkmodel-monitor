(() => {
  const dialog = document.getElementById('image-compare');
  const status = document.getElementById('compare-status');
  const lock = document.getElementById('compare-lock');
  const pixels = document.getElementById('compare-pixels');
  const boxTools = dialog.querySelector('.compare-box-tools');
  const boxSize = document.getElementById('compare-box-size');
  const smaller = document.getElementById('compare-box-smaller');
  const larger = document.getElementById('compare-box-larger');
  const nextFrame = () => new Promise(requestAnimationFrame);
  const clamp = (value, min, max) => Math.max(min, Math.min(max, value));
  let session;

  const panes = [...dialog.querySelectorAll('.compare-pane')].map(element => ({
    viewport: element.querySelector('.compare-viewport'),
    layer: element.querySelector('.compare-layer'),
    image: element.querySelector('img'),
    overlay: element.querySelector('canvas'),
    dimensions: element.querySelector('.compare-dimensions'),
    zoomOut: element.querySelector('[data-zoom="out"]'),
    zoomIn: element.querySelector('[data-zoom="in"]'),
    view: {x: 0, y: 0, scale: 1, dragging: false},
    fit: 1,
    ready: false,
  }));

  const maxScale = pane => Math.max(8, 2 / pane.fit);
  const isLocked = () => lock.getAttribute('aria-pressed') === 'true';

  function panLimit(pane, dimension, viewportSize, scale) {
    const linked = isLocked() ? panes : [pane];
    return Math.min(...linked.map(item => Math.max(0,
      (item.image[dimension] * item.fit * scale - item.viewport[viewportSize]) / 2,
    )));
  }

  function constrain(pane) {
    const {view} = pane;
    const x = panLimit(pane, 'naturalWidth', 'clientWidth', view.scale);
    const y = panLimit(pane, 'naturalHeight', 'clientHeight', view.scale);
    view.x = clamp(view.x, -x, x);
    view.y = clamp(view.y, -y, y);
  }

  function renderPane(pane) {
    const {x, y, scale, dragging} = pane.view;
    pane.layer.style.transform = `translate(calc(-50% + ${x}px), calc(-50% + ${y}px)) scale(${scale})`;
    pane.layer.classList.toggle('dragging', dragging);
    pane.zoomOut.disabled = !pane.ready || scale <= 1;
    pane.zoomIn.disabled = !pane.ready || scale >= maxScale(pane);
  }

  function updateView(pane) {
    if (!session || !pane.ready) return;
    session.lastPane = pane;
    constrain(pane);
    if (isLocked()) {
      const other = panes.find(item => item !== pane);
      const {x, y, scale} = pane.view;
      Object.assign(other.view, {x, y, scale});
      renderPane(other);
    }
    renderPane(pane);
  }

  function fitImages() {
    if (!dialog.open || !session) return;
    const fits = panes.map(pane => pane.ready && Math.min(1,
      pane.viewport.clientWidth / pane.image.naturalWidth,
      pane.viewport.clientHeight / pane.image.naturalHeight,
    ));
    const commonFit = session.sameSize && Math.min(...fits);
    panes.forEach((pane, index) => {
      const fit = commonFit || fits[index];
      if (!fit) return;
      const ratio = fit / pane.fit;
      pane.view.x *= ratio;
      pane.view.y *= ratio;
      pane.fit = fit;
      pane.view.scale = Math.min(pane.view.scale, maxScale(pane));
      pane.layer.style.width = `${pane.image.naturalWidth * fit}px`;
      pane.layer.style.height = `${pane.image.naturalHeight * fit}px`;
    });
    if (isLocked()) {
      updateView(session.lastPane);
    } else {
      for (const pane of panes) {
        if (pane.ready) constrain(pane);
        renderPane(pane);
      }
    }
  }

  const resizeObserver = new ResizeObserver(fitImages);
  for (const pane of panes) {
    resizeObserver.observe(pane.viewport);
    pane.gestures = bindGalleryGestures(pane.layer, {
      state: () => pane.view,
      apply: () => updateView(pane),
      constrain: () => constrain(pane),
      maxScale: () => maxScale(pane),
      move() {},
    });
    pane.zoomIn.onclick = () => {
      pane.view.scale = Math.min(maxScale(pane), pane.view.scale * 1.4);
      updateView(pane);
    };
    pane.zoomOut.onclick = () => {
      pane.view.scale = Math.max(1, pane.view.scale / 1.4);
      updateView(pane);
    };
    pane.viewport.addEventListener('keydown', event => {
      const steps = {ArrowLeft: [-36, 0], ArrowRight: [36, 0], ArrowUp: [0, -36], ArrowDown: [0, 36]};
      const step = steps[event.key];
      if (!step || !pane.ready || pane.view.scale <= 1) return;
      event.preventDefault();
      pane.view.x += step[0];
      pane.view.y += step[1];
      updateView(pane);
    });
  }

  function setPixelOverlay(visible) {
    pixels.setAttribute('aria-pressed', String(visible));
    boxTools.hidden = !visible;
    for (const pane of panes) pane.overlay.hidden = !visible;
  }

  async function openComparison(trigger) {
    const current = {lastPane: panes[0], sameSize: false, boxStep: 3};
    session = current;
    lock.hidden = pixels.hidden = true;
    pixels.disabled = false;
    lock.setAttribute('aria-pressed', 'false');
    setPixelOverlay(false);
    status.textContent = '正在加载图片…';
    const sources = [trigger.dataset.before, trigger.dataset.after];
    panes.forEach((pane, index) => {
      pane.gestures.reset();
      Object.assign(pane.view, {x: 0, y: 0, scale: 1});
      pane.fit = 1;
      pane.ready = false;
      pane.layer.hidden = true;
      pane.dimensions.textContent = '';
      renderPane(pane);
      pane.image.src = sources[index];
    });
    dialog.showModal();
    const loaded = await Promise.allSettled(panes.map(pane => pane.image.decode()));
    if (session !== current || !dialog.open) return;
    panes.forEach((pane, index) => {
      pane.ready = loaded[index].status === 'fulfilled';
      pane.layer.hidden = !pane.ready;
      pane.dimensions.textContent = pane.ready ? `${pane.image.naturalWidth} × ${pane.image.naturalHeight}` : '图片未能加载';
    });
    if (panes.every(pane => pane.ready)) {
      const [before, after] = panes.map(pane => pane.image);
      current.sameSize = before.naturalWidth === after.naturalWidth && before.naturalHeight === after.naturalHeight;
      lock.hidden = pixels.hidden = !current.sameSize;
      status.textContent = current.sameSize ? '' : '图片尺寸不同，可分别缩放查看。';
    } else {
      status.textContent = '部分历史图片无法加载。';
    }
    fitImages();
    if (current.sameSize) setLock(true);
  }

  async function comparePixels(current) {
    const [before, after] = panes.map(pane => pane.image);
    const width = before.naturalWidth, height = before.naturalHeight;
    const mask = new Uint8Array(width * height);
    const canvas = document.createElement('canvas');
    const stripHeight = Math.max(1, Math.min(height, Math.floor(1_000_000 / width)));
    canvas.width = width;
    canvas.height = stripHeight;
    const context = canvas.getContext('2d', {willReadFrequently: true});
    function pixelsFor(image, start, rows) {
      context.clearRect(0, 0, width, rows);
      context.drawImage(image, 0, start, width, rows, 0, 0, width, rows);
      return context.getImageData(0, 0, width, rows).data;
    }
    let count = 0;
    for (let y = 0; y < height; y += stripHeight) {
      await nextFrame();
      if (session !== current || !dialog.open) return;
      const rows = Math.min(stripHeight, height - y);
      const left = pixelsFor(before, y, rows), right = pixelsFor(after, y, rows);
      const offset = y * width;
      for (let i = 0; i < left.length; i += 4) {
        if (left[i] === right[i] && left[i + 1] === right[i + 1] &&
            left[i + 2] === right[i + 2] && left[i + 3] === right[i + 3]) continue;
        mask[offset + i / 4] = 1;
        count++;
      }
    }
    return {width, height, mask, count};
  }

  function boxHasDifference(mask, width, x, y, right, bottom) {
    for (let row = y; row < bottom; row++) {
      for (let column = row * width + x, end = row * width + right; column < end; column++) {
        if (mask[column]) return true;
      }
    }
    return false;
  }

  function drawDifferences(current) {
    const {width, height, mask, count} = current.difference;
    const size = 2 ** current.boxStep;
    const columns = Math.ceil(width / size), rows = Math.ceil(height / size);
    const markers = new ImageData(columns, rows);
    if (count) {
      for (let row = 0; row < rows; row++) {
        const y = row * size;
        for (let column = 0; column < columns; column++) {
          const x = column * size;
          if (!boxHasDifference(mask, width, x, y, Math.min(width, x + size), Math.min(height, y + size))) continue;
          const index = (row * columns + column) * 4;
          markers.data[index] = 255;
          markers.data[index + 3] = 150;
        }
      }
    }
    for (const {overlay} of panes) {
      overlay.width = columns;
      overlay.height = rows;
      overlay.style.width = `${100 * columns * size / width}%`;
      overlay.style.height = `${100 * rows * size / height}%`;
      overlay.getContext('2d').putImageData(markers, 0, 0);
    }
    boxSize.textContent = `${size} × ${size} 像素`;
    smaller.disabled = current.boxStep === 0;
    larger.disabled = current.boxStep === current.maxBoxStep;
  }

  function setLock(enabled) {
    lock.setAttribute('aria-pressed', String(enabled));
    if (enabled) updateView(session.lastPane);
  }

  lock.onclick = () => setLock(!isLocked());

  pixels.onclick = async () => {
    const current = session;
    if (!current?.sameSize) return;
    if (pixels.getAttribute('aria-pressed') === 'true') {
      setPixelOverlay(false);
      status.textContent = '';
      return;
    }
    setLock(true);
    pixels.disabled = true;
    status.textContent = '正在比较原始像素…';
    try {
      current.difference ??= await comparePixels(current);
      if (session !== current || !dialog.open) return;
      const {width, height, count} = current.difference;
      current.maxBoxStep = Math.ceil(Math.log2(Math.max(width, height)));
      current.boxStep = Math.min(current.boxStep, current.maxBoxStep);
      drawDifferences(current);
      setPixelOverlay(true);
      status.textContent = count ? `${count.toLocaleString('zh-CN')} 个像素不同` : '两张图片像素一致。';
    } catch {
      if (session === current && dialog.open) status.textContent = '像素对比失败。';
    } finally {
      if (session === current) pixels.disabled = false;
    }
  };

  function changeBoxSize(step) {
    if (!session?.difference) return;
    session.boxStep = clamp(session.boxStep + step, 0, session.maxBoxStep);
    drawDifferences(session);
  }
  smaller.onclick = () => changeBoxSize(-1);
  larger.onclick = () => changeBoxSize(1);

  document.getElementById('detail').addEventListener('click', event => {
    const trigger = event.target.closest('.compare-trigger');
    if (trigger && !dialog.open) openComparison(trigger);
  });
  dialog.addEventListener('close', () => {
    if (dialog.open) return;
    session = undefined;
    for (const pane of panes) {
      pane.gestures.reset();
      pane.image.removeAttribute('src');
      pane.overlay.width = pane.overlay.height = 1;
    }
  });
})();
