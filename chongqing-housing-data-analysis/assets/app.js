/* 重庆二手房数据分析看板 — 纯静态前端
 * 数据：data/charts.json（ECharts 配置）、data/houses.json（房源明细）、
 *       data/meta.json（区县/小区索引）、data/model.json（XGBoost 树结构）
 */
(function () {
  "use strict";

  var state = {
    charts: null,
    meta: null,
    houses: null,
    model: null,
    filter: { dist: "", min: "", max: "" },
    page: 1,
    pageSize: 50,
    housesLoaded: false,
    modelLoaded: false,
    commList: []
  };

  var CHART_IDS = {
    chart_count: "c_count",
    chart_price: "c_price",
    pie: "c_pie",
    price_dist: "c_dist",
    word_cloud: "c_word",
    top10_high: "c_high",
    top10_low: "c_low"
  };
  var chartInstances = {};

  /* ---------------- 工具 ---------------- */
  function $(id) { return document.getElementById(id); }

  function fetchJSON(url) {
    return fetch(url, { cache: "force-cache" }).then(function (r) {
      if (!r.ok) throw new Error(url + " 加载失败（HTTP " + r.status + "）");
      return r.json();
    });
  }

  function esc(s) {
    return String(s == null ? "" : s).replace(/[&<>"']/g, function (c) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c];
    });
  }

  function fmt(n) {
    return Number(n).toLocaleString("zh-CN");
  }

  /* ---------------- 标签页 ---------------- */
  function initTabs() {
    var btns = document.querySelectorAll(".tab-btn");
    btns.forEach(function (btn) {
      btn.addEventListener("click", function () {
        var target = btn.getAttribute("data-tab");
        btns.forEach(function (b) { b.classList.toggle("active", b === btn); });
        document.querySelectorAll(".tab-content").forEach(function (sec) {
          sec.classList.toggle("show", sec.id === target);
        });
        history.replaceState(null, "", "#" + target);
        if (target === "chartTab") resizeCharts();
        if (target === "dataTab") ensureHouses();
        if (target === "predictTab") ensureModel();
      });
    });
    var hash = (location.hash || "").replace("#", "");
    if (hash && document.getElementById(hash)) {
      var btn = document.querySelector('.tab-btn[data-tab="' + hash + '"]');
      if (btn) btn.click();
    }
  }

  /* ---------------- 图表 ---------------- */
  function renderCharts() {
    Object.keys(CHART_IDS).forEach(function (key) {
      var opt = state.charts[key];
      var el = $(CHART_IDS[key]);
      if (!opt || !el) return;
      var ins = echarts.init(el);
      ins.setOption(opt);
      chartInstances[key] = ins;
    });
  }

  function resizeCharts() {
    Object.keys(chartInstances).forEach(function (k) { chartInstances[k].resize(); });
  }

  /* ---------------- 房源数据 ---------------- */
  function ensureHouses() {
    if (state.housesLoaded) return;
    state.housesLoaded = true;
    fetchJSON("data/houses.json")
      .then(function (data) {
        state.houses = data;
        buildDistrictOptions();
        renderHouseTable();
      })
      .catch(function (e) {
        $("house_table").innerHTML = '<div class="empty-tip">房源数据加载失败：' + esc(e.message) + "</div>";
      });
  }

  function buildDistrictOptions() {
    var sel = $("f_dist");
    if (sel.options.length > 1) return;
    state.meta.districts.forEach(function (d) {
      var o = document.createElement("option");
      o.value = d.name;
      o.textContent = d.name + "（" + fmt(d.count) + "）";
      sel.appendChild(o);
    });
  }

  function filteredRows() {
    var rows = state.houses.rows;
    var f = state.filter;
    var min = f.min === "" ? null : Number(f.min);
    var max = f.max === "" ? null : Number(f.max);
    if (!f.dist && min === null && max === null) return rows;
    return rows.filter(function (r) {
      if (f.dist && r[0] !== f.dist) return false;
      if (min !== null && r[3] < min) return false;
      if (max !== null && r[3] > max) return false;
      return true;
    });
  }

  function renderHouseTable() {
    if (!state.houses) return;
    var rows = filteredRows();
    var total = rows.length;
    var totalPage = Math.max(1, Math.ceil(total / state.pageSize));
    if (state.page > totalPage) state.page = totalPage;
    var start = (state.page - 1) * state.pageSize;
    var slice = rows.slice(start, start + state.pageSize);

    $("house_title").textContent = "房源列表（共 " + fmt(total) + " 条）";

    if (!total) {
      $("house_table").innerHTML = '<div class="empty-tip">没有符合条件的房源，请调整筛选区间。</div>';
      $("house_pager").innerHTML = "";
      return;
    }

    var html = '<table class="house-table"><thead><tr><th>区县</th><th>小区</th><th>总价(万)</th><th>单价(元/㎡)</th></tr></thead><tbody>';
    slice.forEach(function (r) {
      html += "<tr><td>" + esc(r[0]) + "</td><td>" + esc(r[1]) + "</td><td>" +
        r[2] + "</td><td>" + fmt(r[3]) + "</td></tr>";
    });
    html += "</tbody></table>";
    $("house_table").innerHTML = html;
    renderPager(totalPage);
  }

  function renderPager(totalPage) {
    var p = state.page, out = [];
    out.push('<button data-p="1" ' + (p === 1 ? "disabled" : "") + ">首页</button>");
    out.push('<button data-p="' + (p - 1) + '" ' + (p === 1 ? "disabled" : "") + ">上一页</button>");
    var from = Math.max(1, p - 2), to = Math.min(totalPage, from + 4);
    for (var i = from; i <= to; i++) {
      out.push('<button data-p="' + i + '" class="' + (i === p ? "active" : "") + '">' + i + "</button>");
    }
    out.push('<button data-p="' + (p + 1) + '" ' + (p === totalPage ? "disabled" : "") + ">下一页</button>");
    out.push('<button data-p="' + totalPage + '" ' + (p === totalPage ? "disabled" : "") + ">末页</button>");
    out.push('<span class="page-info">第 ' + p + " / " + totalPage + " 页</span>");
    $("house_pager").innerHTML = out.join("");
    $("house_pager").querySelectorAll("button[data-p]").forEach(function (b) {
      b.addEventListener("click", function () {
        var target = Number(b.getAttribute("data-p"));
        if (target >= 1 && target <= totalPage && target !== state.page) {
          state.page = target;
          renderHouseTable();
          window.scrollTo({ top: 0, behavior: "smooth" });
        }
      });
    });
  }

  function bindHouseFilters() {
    $("btn_filter").addEventListener("click", function () {
      state.filter = { dist: $("f_dist").value, min: $("f_min").value.trim(), max: $("f_max").value.trim() };
      state.page = 1;
      renderHouseTable();
    });
    $("btn_reset").addEventListener("click", function () {
      $("f_dist").value = ""; $("f_min").value = ""; $("f_max").value = "";
      state.filter = { dist: "", min: "", max: "" };
      state.page = 1;
      renderHouseTable();
    });
  }

  /* ---------------- 预测 ---------------- */
  function ensureModel() {
    if (state.modelLoaded) return;
    state.modelLoaded = true;
    fetchJSON("data/model.json")
      .then(function (m) {
        state.model = m;
        $("tipText").textContent = "模型已就绪：100 棵回归树在浏览器端本地推理，" +
          m.communities.length.toLocaleString("zh-CN") + " 个小区、36 个区县可选。";
        buildPredictDistricts();
      })
      .catch(function (e) {
        $("tipText").textContent = "模型加载失败：" + e.message;
      });
  }

  function buildPredictDistricts() {
    var sel = $("p_dist");
    if (sel.options.length > 1) return;
    state.meta.districts.forEach(function (d) {
      var o = document.createElement("option");
      o.value = d.name;
      o.textContent = d.name;
      sel.appendChild(o);
    });
  }

  function refreshCommunitySelect() {
    var dist = $("p_dist").value;
    var kw = $("p_search").value.trim();
    var commSel = $("p_comm");
    commSel.innerHTML = "";
    if (!dist) {
      commSel.innerHTML = '<option value="">请先选择区县</option>';
      state.commList = [];
      return;
    }
    var list = (state.meta.communities[dist] || []).filter(function (c) {
      return !kw || c.name.indexOf(kw) >= 0;
    });
    state.commList = list;
    if (!list.length) {
      commSel.innerHTML = '<option value="">无匹配小区</option>';
      return;
    }
    var frag = document.createDocumentFragment();
    list.slice(0, 500).forEach(function (c) {
      var o = document.createElement("option");
      o.value = c.name;
      o.textContent = c.name + "（" + fmt(c.count) + " 套，均价 " + fmt(c.avg) + "）";
      frag.appendChild(o);
    });
    commSel.appendChild(frag);
  }

  function predictTree(node, x) {
    while (node[0] !== null) {
      node = x[node[0]] < node[1] ? node[2] : node[3];
    }
    return node[3];
  }

  function predictUnitPrice(district, community, totalPrice) {
    var m = state.model;
    var di = m.districts.indexOf(district);
    var ci = m.communities.indexOf(community);
    if (di < 0 || ci < 0) return null;
    var x = [di, ci, totalPrice];
    var sum = m.base_score;
    for (var i = 0; i < m.trees.length; i++) sum += predictTree(m.trees[i], x);
    return Math.round(sum * 100) / 100;
  }

  function bindPredict() {
    $("p_dist").addEventListener("change", refreshCommunitySelect);
    $("p_search").addEventListener("input", refreshCommunitySelect);
    $("btn_predict").addEventListener("click", runPredict);
  }

  function runPredict() {
    if (!state.model) {
      alert("模型尚未加载完成，请稍候再试。");
      return;
    }
    var dist = $("p_dist").value;
    var comm = $("p_comm").value;
    var total = Number($("p_total").value);
    if (!dist || !comm) { alert("请选择区县和小区。"); return; }
    if (!total || total <= 0) { alert("请输入有效的房屋总价。"); return; }

    var price = predictUnitPrice(dist, comm, total);
    if (price === null) { alert("该组合不在模型训练范围内，无法预测。"); return; }

    var box = $("predictResultBox");
    box.style.display = "block";

    var commMeta = (state.meta.communities[dist] || []).filter(function (c) { return c.name === comm; })[0];
    var cmp = "";
    if (commMeta && commMeta.avg) {
      var diff = ((price - commMeta.avg) / commMeta.avg) * 100;
      var cls = diff >= 0 ? "up" : "down";
      var sign = diff >= 0 ? "+" : "";
      cmp = '<div class="cmp">该小区挂牌均价 ' + fmt(commMeta.avg) + " 元/㎡，" +
        '模型偏差 <span class="' + cls + '">' + sign + diff.toFixed(1) + "%</span>（样本 " +
        fmt(commMeta.count) + " 套）</div>";
    }

    $("resultText").innerHTML =
      "区县：" + esc(dist) + "　小区：" + esc(comm) + "　总价：" + total + " 万元<br>" +
      '<span class="big">' + fmt(price) + " 元/㎡</span>" + cmp;

    var el = $("predictChart");
    var ins = chartInstances.predict || echarts.init(el);
    chartInstances.predict = ins;
    ins.setOption({
      title: { text: "预测单价与该小区挂牌均价对比", left: "center", textStyle: { fontSize: 14 } },
      tooltip: { trigger: "axis" },
      grid: { left: 70, right: 30, top: 60, bottom: 50 },
      yAxis: { type: "value", name: "元/㎡", scale: true },
      xAxis: { type: "category", data: ["模型预测", "小区挂牌均价"] },
      series: [{
        type: "bar", barWidth: "42%",
        data: [
          { value: price, itemStyle: { color: "#1677ff" } },
          { value: commMeta ? commMeta.avg : null, itemStyle: { color: "#8fa6bd" } }
        ],
        label: { show: true, position: "top", formatter: function (p) { return fmt(p.value); } }
      }]
    }, true);
    ins.resize();
    box.scrollIntoView({ behavior: "smooth", block: "start" });
  }

  /* ---------------- 启动 ---------------- */
  function boot() {
    initTabs();
    bindHouseFilters();
    bindPredict();

    Promise.all([fetchJSON("data/charts.json"), fetchJSON("data/meta.json")])
      .then(function (res) {
        state.charts = res[0];
        state.meta = res[1];
        renderCharts();
        var totalHouses = state.meta.districts.reduce(function (a, d) { return a + d.count; }, 0);
        $("tipText").textContent =
          "数据说明：共 " + fmt(totalHouses) + " 条重庆二手房挂牌记录，覆盖 " +
          state.meta.districts.length + " 个区县。图表支持缩放、切换柱状/折线、导出图片；" +
          "单价预测由 XGBoost 模型在浏览器本地完成。";
      })
      .catch(function (e) {
        $("tipText").textContent = "数据加载失败：" + e.message + "（请确认通过 HTTP 访问，而非直接打开本地文件）";
      });

    var timer = null;
    window.addEventListener("resize", function () {
      clearTimeout(timer);
      timer = setTimeout(resizeCharts, 180);
    });
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", boot);
  } else {
    boot();
  }
})();
