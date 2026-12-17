(function () {
  'use strict';
  var $ = function (s, r) { return (r || document).querySelector(s); };
  var $$ = function (s, r) { return Array.prototype.slice.call((r || document).querySelectorAll(s)); };
  function esc(v) {
    return String(v == null ? '' : v).replace(/[&<>"']/g, function (c) {
      return ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[c];
    });
  }
  function setStatus(el, t) { if (el) el.textContent = t; }
  // Field order for the compact row-array indexes (kept in sync with scripts/build_search_index.py).
  var SPECS = {
    artworks: ['id','title','url','date_display','artist_title','artist_ids','department_id','department_title','classification_ids','style_ids','subject_ids','material_ids','technique_ids','theme_ids','gallery_ids','flags','date_start','main_reference_number','artwork_type_title','image','image_alt','classification_titles','style_titles','subject_titles'],
    artists: ['id','title','url','slug','description','agent_type_title','birth_date','death_date','artwork_count'],
    exhibitions: ['id','title','url','status','date_display','summary','start','end','state'],
    events: ['id','title','url','date_display','start','short_description','location','is_free'],
    articles: ['id','title','url','summary'],
    pages: ['id','title','url','summary'],
    publications: ['id','title','url','summary','kind'],
    press: ['id','title','url','summary'],
    educator: ['id','title','url','summary'],
    highlights: ['id','title','url','summary']
  };
  var TYPES = Object.keys(SPECS);
  var cache = {};
  function indexOf(spec) {
    var m = {};
    for (var i = 0; i < spec.length; i++) m[spec[i]] = i;
    return m;
  }
  function loadIndex(type) {
    if (cache[type]) return Promise.resolve(cache[type]);
    return fetch('/search-data/' + type + '.json').then(function (r) {
      if (!r.ok) throw new Error('HTTP ' + r.status);
      return r.json();
    }).then(function (data) {
      var spec = SPECS[type] || data.f;
      var map = indexOf(spec);
      cache[type] = { spec: spec, map: map, rows: data.r || [] };
      return cache[type];
    });
  }
  function value(row, idx, name) {
    var i = idx[name];
    return i === undefined ? undefined : row[i];
  }
  function hasAny(row, idx, name, values) {
    var arr = value(row, idx, name) || [];
    if (arr && arr.length !== undefined && typeof arr === 'object' && !Array.isArray(arr)) arr = [arr];
    for (var i = 0; i < values.length; i++) {
      if (Array.isArray(arr)) { if (arr.map(String).indexOf(String(values[i])) !== -1) return true; }
      else if (String(arr) === String(values[i])) return true;
    }
    return false;
  }
  function artworkCard(row, idx) {
    var image = value(row, idx, 'image');
    var img = image ? '<img src="' + esc(image) + '" alt="' + esc(value(row, idx, 'image_alt') || '') + '" loading="lazy" decoding="async" width="400" height="300">' : '<span class="ph" aria-hidden="true"></span>';
    var sub = value(row, idx, 'artist_title') || '';
    var date = value(row, idx, 'date_display') || '';
    return '<li class="card"><a href="' + esc(value(row, idx, 'url')) + '">' + img + '<span class="meta"><strong>' + esc(value(row, idx, 'title')) + '</strong>' + (sub ? '<small>' + esc(sub) + '</small>' : '') + (date ? '<small>' + esc(date) + '</small>' : '') + '</span></a></li>';
  }
  function genericCard(it) {
    var img = it.image ? '<img src="' + esc(it.image) + '" alt="' + esc(it.image_alt || it.title || '') + '" loading="lazy" decoding="async" width="400" height="300">' : '<span class="ph" aria-hidden="true"></span>';
    return '<li class="card"><a href="' + esc(it.url) + '">' + img + '<span class="meta">' + (it.subtitle ? '<em>' + esc(it.subtitle) + '</em>' : '') + '<strong>' + esc(it.title) + '</strong>' + (it.date ? '<small>' + esc(it.date) + '</small>' : '') + (it.summary ? '<span class="sum">' + esc(it.summary) + '</span>' : '') + '</span></a></li>';
  }
  function pageButtons(nav, page, pages, go) {
    if (!nav) return;
    nav.innerHTML = '';
    if (pages <= 1) return;
    function add(label, target, current, disabled) {
      var b = document.createElement('button');
      b.type = 'button'; b.textContent = label;
      if (current) b.setAttribute('aria-current', 'page');
      if (disabled) b.disabled = true;
      else if (!current) b.addEventListener('click', function () { go(target); });
      nav.appendChild(b);
    }
    add('Previous', page - 1, false, page <= 1);
    var start = Math.max(1, page - 2), end = Math.min(pages, page + 2);
    if (start > 1) { add('1', 1, page === 1, false); if (start > 2) nav.appendChild(document.createTextNode('…')); }
    for (var i = start; i <= end; i++) add(String(i), i, i === page, false);
    if (end < pages) { if (end < pages - 1) nav.appendChild(document.createTextNode('…')); add(String(pages), pages, page === pages, false); }
    add('Next', page + 1, false, page >= pages);
  }
  // Collection: compact index rows filtered directly without materialising 140k objects.
  function initCollection() {
    var app = $('#collection-app');
    if (!app) return;
    var form = $('[data-collection-form]', app);
    var list = $('#artworksList', app);
    var status = $('#collection-status', app);
    var nav = $('#collection-pagination', app);
    var perPage = 50;
    var indexUrl = app.getAttribute('data-search-index') || '/search-data/artworks.json';
    var loaded = null;
    function load() {
      if (loaded) return loaded;
      setStatus(status, 'Loading compact collection index…');
      loaded = loadIndex('artworks');
      return loaded;
    }
    function readForm() {
      var p = new URLSearchParams();
      if (form) $$('input,select', form).forEach(function (el) {
        if (el.type === 'checkbox') { if (el.checked) p.set(el.name, el.value); }
        else if (el.value && el.name) p.set(el.name, el.value);
      });
      return p;
    }
    function writeForm(p) {
      if (!form) return;
      $$('input,select', form).forEach(function (el) {
        if (el.type === 'checkbox') el.checked = p.get(el.name) === el.value;
        else if (p.has(el.name)) el.value = p.get(el.name);
      });
    }
    function filterRows(data, p) {
      var idx = data.map, rows = data.rows;
      var q = (p.get('q') || '').trim().toLowerCase();
      var terms = q ? q.split(/\s+/) : null;
      var artistIds = (p.get('artist_ids') || '').split(',').filter(Boolean);
      var deptIds = (p.get('department_ids') || '').split(',').filter(Boolean);
      var galleryIds = (p.get('gallery_ids') || '').split(',').filter(Boolean);
      var classIds = (p.get('classification_ids') || '').split(',').filter(Boolean);
      var styleIds = (p.get('style_ids') || '').split(',').filter(Boolean);
      var subjectIds = (p.get('subject_ids') || '').split(',').filter(Boolean);
      var materialIds = (p.get('material_ids') || '').split(',').filter(Boolean);
      var techIds = (p.get('technique_ids') || '').split(',').filter(Boolean);
      var themeIds = (p.get('theme_ids') || '').split(',').filter(Boolean);
      var onlyPublic = p.get('is_public_domain') === '1';
      var onlyView = p.get('is_on_view') === '1';
      var includeDeacc = p.get('is_deaccessioned') === '1';
      var dStart = p.get('date-start') ? Number(p.get('date-start')) : null;
      var dEnd = p.get('date-end') ? Number(p.get('date-end')) : null;
      var out = [];
      var iTitle = idx.title, iUrl = idx.url, iDate = idx.date_display, iArtist = idx.artist_title,
        iRef = idx.main_reference_number, iType = idx.artwork_type_title, iDeptT = idx.department_title,
        iClassT = idx.classification_titles, iStyleT = idx.style_titles, iSubjT = idx.subject_titles,
        iFlags = idx.flags, iDateStart = idx.date_start, iImage = idx.image, iAlt = idx.image_alt,
        iId = idx.id, iArtistIds = idx.artist_ids, iDept = idx.department_id, iGallery = idx.gallery_ids,
        iClass = idx.classification_ids, iStyle = idx.style_ids, iSubj = idx.subject_ids,
        iMat = idx.material_ids, iTech = idx.technique_ids, iTheme = idx.theme_ids;
      function intersects(arr, wanted) {
        if (!wanted.length) return true;
        if (!arr) return false;
        for (var k = 0; k < wanted.length; k++) if (arr.indexOf(wanted[k]) !== -1 || arr.map(String).indexOf(wanted[k]) !== -1) return true;
        return false;
      }
      for (var r = 0; r < rows.length; r++) {
        var row = rows[r];
        var flags = row[iFlags] || 0;
        if (!includeDeacc && (flags & 4)) continue;
        if (onlyPublic && !(flags & 1)) continue;
        if (onlyView && !(flags & 2)) continue;
        if (terms) {
          var hay = [row[iTitle], row[iArtist], row[iRef], row[iDate], row[iType], row[iDeptT]];
          if (row[iClassT]) hay = hay.concat(row[iClassT]);
          if (row[iStyleT]) hay = hay.concat(row[iStyleT]);
          if (row[iSubjT]) hay = hay.concat(row[iSubjT]);
          var text = hay.join(' ').toLowerCase();
          var ok = true;
          for (var t = 0; t < terms.length; t++) if (text.indexOf(terms[t]) === -1) { ok = false; break; }
          if (!ok) continue;
        }
        if (artistIds.length && !intersects(row[iArtistIds], artistIds)) continue;
        if (deptIds.length && deptIds.indexOf(String(row[iDept])) === -1) continue;
        if (galleryIds.length && !intersects(row[iGallery], galleryIds)) continue;
        if (classIds.length && !intersects(row[iClass], classIds)) continue;
        if (styleIds.length && !intersects(row[iStyle], styleIds)) continue;
        if (subjectIds.length && !intersects(row[iSubj], subjectIds)) continue;
        if (materialIds.length && !intersects(row[iMat], materialIds)) continue;
        if (techIds.length && !intersects(row[iTech], techIds)) continue;
        if (themeIds.length && !intersects(row[iTheme], themeIds)) continue;
        if (dStart !== null && Number(row[iDateStart] || 0) < dStart) continue;
        if (dEnd !== null && Number(row[iDateStart] || 0) > dEnd) continue;
        out.push(row);
      }
      return out;
    }
    function sortRows(rows, idx, by) {
      var iTitle = idx.title, iDate = idx.date_start, iId = idx.id;
      if (by === 'title-asc') rows.sort(function (a, b) { return String(a[iTitle]).localeCompare(String(b[iTitle])); });
      else if (by === 'title-desc') rows.sort(function (a, b) { return String(b[iTitle]).localeCompare(String(a[iTitle])); });
      else if (by === 'date-desc') rows.sort(function (a, b) { return Number(b[iDate] || -9999) - Number(a[iDate] || -9999); });
      else if (by === 'date-asc') rows.sort(function (a, b) { return Number(a[iDate] || 9999) - Number(b[iDate] || 9999); });
      else rows.sort(function (a, b) { return Number(a[iId]) - Number(b[iId]); });
      return rows;
    }
    function render(p) {
      var page = Math.max(1, parseInt(p.get('page') || '1', 10) || 1);
      load().then(function (data) {
        var out = filterRows(data, p);
        sortRows(out, data.map, p.get('sort_by') || 'id-asc');
        var pages = Math.max(1, Math.ceil(out.length / perPage));
        if (page > pages) page = pages;
        var start = (page - 1) * perPage;
        var slice = out.slice(start, start + perPage);
        list.innerHTML = slice.map(function (row) { return artworkCard(row, data.map); }).join('');
        setStatus(status, out.length.toLocaleString('en-US') + ' artworks match · page ' + page + ' of ' + pages + ' · compact local index (' + data.rows.length.toLocaleString('en-US') + ' rows, ' + data.spec.length + ' fields)');
        pageButtons(nav, page, pages, function (n) {
          var np = new URLSearchParams(window.location.search); np.set('page', String(n));
          update(np, true); window.scrollTo({ top: 0, behavior: 'smooth' });
        });
      }).catch(function (e) { setStatus(status, 'Could not load the local collection index: ' + e.message); });
    }
    function update(p, push) {
      var qs = p.toString();
      if (push) history.pushState({ collection: true }, '', '/collection' + (qs ? '?' + qs : ''));
      writeForm(p); render(p);
    }
    if (form) form.addEventListener('submit', function (e) { e.preventDefault(); var p = readForm(); p.delete('page'); update(p, true); });
    window.addEventListener('popstate', function () { if ($('#collection-app')) update(new URLSearchParams(window.location.search), false); });
    var p0 = new URLSearchParams(window.location.search);
    writeForm(p0);
    if (p0.toString()) render(p0);
  }
  function initSearch() {
    var app = $('#search-app');
    if (!app) return;
    var type = app.getAttribute('data-search-type') || 'all';
    var form = $('[data-search-form]', app);
    var input = $('#site-search', app);
    var results = $('#search-results', app);
    var status = $('#search-status', app);
    var nav = $('#search-pagination', app);
    var perPage = 20, page = 1;
    var loaded = null;
    function load() {
      if (loaded) return loaded;
      var list = type === 'all' ? TYPES : [type];
      loaded = Promise.all(list.map(function (t) {
        return loadIndex(t).then(function (d) { return { type: t, data: d }; }).catch(function () { return null; });
      }));
      return loaded;
    }
    function run() {
      var q = (input && input.value || '').trim();
      if (!q) { setStatus(status, 'Enter a query to search locally generated indexes of the pinned public dataset.'); results.innerHTML = ''; nav.innerHTML = ''; return; }
      setStatus(status, 'Searching local static indexes for “' + q + '”…');
      load().then(function (buckets) {
        var terms = q.toLowerCase().split(/\s+/).filter(Boolean);
        var matched = [];
        buckets.forEach(function (b) {
          if (!b) return;
          var d = b.data, idx = d.map, rows = d.rows;
          var fields = Object.keys(idx).filter(function (k) { return ['id','title','url','summary','artist_title','date_display','description','agent_type_title','status','short_description','location','subtitle'].indexOf(k) !== -1; });
          for (var r = 0; r < rows.length; r++) {
            var row = rows[r];
            var hay = [];
            for (var f = 0; f < fields.length; f++) { var v = row[idx[fields[f]]]; if (v) hay.push(Array.isArray(v) ? v.join(' ') : v); }
            var text = hay.join(' ').toLowerCase();
            var ok = true;
            for (var t = 0; t < terms.length; t++) if (text.indexOf(terms[t]) === -1) { ok = false; break; }
            if (ok) matched.push({
              title: row[idx.title], url: row[idx.url], summary: row[idx.summary] || row[idx.description] || row[idx.short_description] || '',
              subtitle: b.type, date: row[idx.date_display] || '', image: row[idx.image] || null, image_alt: row[idx.image_alt] || ''
            });
            if (matched.length > 5000) break;
          }
        });
        var pages = Math.max(1, Math.ceil(matched.length / perPage));
        if (page > pages) page = 1;
        var slice = matched.slice((page - 1) * perPage, page * perPage);
        results.innerHTML = slice.map(genericCard).join('');
        setStatus(status, matched.length.toLocaleString('en-US') + ' local records match “' + q + '” · page ' + page + ' of ' + pages + (matched.length > 5000 ? ' (first 5,000 matches)' : ''));
        pageButtons(nav, page, pages, function (n) { page = n; run(); window.scrollTo({ top: 0, behavior: 'smooth' }); });
        if (!matched.length) results.innerHTML = '<li class="by">No matching records in the local indexes. Try a shorter query or another record family.</li>';
      }).catch(function (e) { setStatus(status, 'Search index unavailable: ' + e.message); });
    }
    if (form) form.addEventListener('submit', function (e) {
      e.preventDefault(); page = 1;
      var u = new URL(window.location.href); if (input.value) u.searchParams.set('q', input.value); else u.searchParams.delete('q');
      history.replaceState(null, '', u.toString()); run();
    });
    var initial = new URLSearchParams(window.location.search).get('q');
    if (initial) { if (input) input.value = initial; run(); }
  }
  function initEvents() {
    var list = $('#events-listing');
    var form = list && list.closest('section') && list.closest('section').querySelector('form');
    if (!list || !form) return;
    var input = form.querySelector('input[name="q"]');
    form.addEventListener('submit', function (e) {
      e.preventDefault(); var q = (input.value || '').trim().toLowerCase();
      $$('li', list).forEach(function (li) { li.style.display = !q || li.textContent.toLowerCase().indexOf(q) !== -1 ? '' : 'none'; });
    });
  }
  document.addEventListener('DOMContentLoaded', function () { initCollection(); initSearch(); initEvents(); });
})();
