const siteReadiness = {
  report: null,
  observedVersion: null,
  visits: new Map(),

  clearVisits() {
    this.observedVersion = null;
    this.visits.clear();
  },

  resetReport() {
    this.report = null;
    $('site-check-mobile-list').replaceChildren();
    $('site-check-js-list').replaceChildren();
    $('site-check-mobile-status').textContent = 'Готовим статические снимки…';
    $('site-check-js-status').textContent = '';
    $('site-check-next-page').hidden = true;
  },

  observe({projectId, versionId}, page, message) {
    const key = projectId + ':' + versionId;
    if (this.observedVersion !== key) {
      this.visits.clear();
      this.observedVersion = key;
    }
    if (!this.visits.has(page)) this.visits.set(page, {opened: false, errors: new Set(), truncated: false});
    const visit = this.visits.get(page);
    if (message.type === 'ready') visit.opened = true;
    else {
      const error = typeof message.text === 'string' ? message.text.trim().slice(0, 300) : '';
      if (!error || visit.errors.has(error) || visit.truncated) return;
      if (visit.errors.size < 20) visit.errors.add(error);
      else visit.truncated = true;
    }
    if (this.isActive(this.report) && this.report.key === key) this.renderJavaScript(this.report);
  },

  isActive(report) {
    return !!report && report === this.report && !report.signal.aborted && $('site-check-dialog').open &&
      currentProject?.id === report.projectId && (previewVersion?.id || currentProject.version?.id) === report.versionId;
  },

  renderJavaScript(report) {
    const visits = this.observedVersion === report.key ? this.visits : new Map();
    const remaining = report.pages.filter(page => !visits.get(page)?.opened);
    const opened = report.pages.length - remaining.length;
    const issues = [];
    for (const page of report.pages) {
      const visit = visits.get(page);
      if (!visit) continue;
      for (const message of visit.errors) issues.push({file:page, kind:'preview_js', message});
      if (visit.truncated) issues.push({file:page, kind:'preview_js', message:'Показаны первые 20 разных ошибок.'});
    }
    const status = `Открыто страниц в предпросмотре: ${opened} из ${report.pages.length}.`;
    $('site-check-js-status').textContent = status + (issues.length ? '' :
      opened ? ' Ошибок пока не зафиксировано.' :
        ' Откройте страницу в режиме «Просмотр», чтобы начать сбор ошибок.');
    const list = $('site-check-js-list');
    list.replaceChildren(...issues.map(item => siteTools.issueRow(item, report.projectId, report.versionId)));
    const next = $('site-check-next-page');
    next.hidden = !remaining.length || !visualEditor.context?.url;
    next.textContent = remaining.length ? 'Открыть в просмотре · ' + remaining[0] : '';
    next.onclick = remaining.length ? () => siteTools.openIssue({file:remaining[0], kind:'preview_js'},
      report.projectId, report.versionId) : null;
  },

  async check(projectId, versionId, pages, signal) {
    const report = {projectId, versionId, pages, signal, key:projectId + ':' + versionId};
    this.report = report;
    this.renderJavaScript(report);
    const status = $('site-check-mobile-status'), list = $('site-check-mobile-list');
    let checked = 0, limited = 0, failed = 0, overflowing = 0;
    for (const file of pages) {
      if (!this.isActive(report)) return;
      status.textContent = `Измеряем статические снимки · ${checked+failed} из ${pages.length}.`;
      try {
        const path = `/api/projects/${projectId}/versions/${versionId}/snapshot?page=${encodeURIComponent(file)}`;
        const snapshot = await api(path, {signal});
        if (!this.isActive(report)) return;
        const overflow = await this.measure(snapshot.html, signal);
        if (!this.isActive(report)) return;
        checked++;
        if (snapshot.limited) limited++;
        if (overflow) {
          overflowing++;
          const item = {file, kind:'preview_overflow', message:`Страница шире области просмотра на ${overflow} px.`};
          list.append(siteTools.issueRow(item, projectId, versionId));
        }
      } catch (_) {
        if (!this.isActive(report)) return;
        failed++;
        list.append(siteTools.issueRow({file, kind:'preview_overflow', message:'Не удалось измерить страницу.'},
          projectId, versionId));
      }
    }
    status.textContent = `Измерено по статическим снимкам: ${checked} из ${pages.length}. Страниц с переполнением: ${overflowing}.` +
      (limited ? ` Не все ресурсы доступны на снимках (${limited} стр.).` : '') +
      (failed ? ` Не удалось измерить: ${failed}.` : '');
  },

  measure(html, signal) {
    const frame = document.createElement('iframe');
    frame.className = 'site-check-measurement';
    // The parent can read the layout. Scripts, forms and popups remain sandboxed.
    frame.setAttribute('sandbox', 'allow-same-origin');
    frame.setAttribute('aria-hidden', 'true');
    frame.referrerPolicy = 'no-referrer';
    frame.tabIndex = -1;
    frame.style.width = previewSize.presets.mobile + 'px';
    return new Promise((resolve, reject) => {
      const finish = (error, overflow) => {
        clearTimeout(timeout);
        signal.removeEventListener('abort', abort);
        frame.remove();
        if (error) reject(error);
        else resolve(overflow);
      };
      const abort = () => finish(new Error('Проверка отменена.'));
      const timeout = setTimeout(() => finish(new Error('Страница не загрузилась.')), 8000);
      signal.addEventListener('abort', abort, {once:true});
      frame.addEventListener('load', async () => {
        try {
          const page = frame.contentDocument;
          if (page?.URL !== 'about:srcdoc') throw new Error('Снимок недоступен.');
          const images = [...page.images].filter(image => image.loading === 'lazy' && image.hasAttribute('src'));
          for (const image of images) image.loading = 'eager';
          await Promise.allSettled(images.map(image => image.decode()));
          if (!frame.isConnected) return;
          const viewport = page.compatMode === 'BackCompat' ? page.body : page.documentElement;
          const scroller = page.scrollingElement || viewport;
          finish(null, Math.max(0, scroller.scrollWidth - viewport.clientWidth));
        } catch (error) {
          finish(error);
        }
      }, {once:true});
      frame.srcdoc = html;
      if (signal.aborted) abort();
      else $('site-check-dialog').append(frame);
    });
  },
};
