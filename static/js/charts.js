(() => {
  const palette = ['#6685f5', '#26b6aa', '#f3ab57', '#9a7af7', '#ec7890', '#50b6df', '#a7c66a', '#ef8e58'];
  const money = value => '$' + Number(value).toLocaleString(undefined, {minimumFractionDigits: 2, maximumFractionDigits: 2});
  const base = {responsive: true, maintainAspectRatio: false, animation: {duration: 550}, plugins: {legend: {labels: {usePointStyle: true, boxWidth: 8, padding: 18, color: '#68758c', font: {family: 'DM Sans', size: 11}}}}};
  const init = data => {
    const make = (id, config) => { const el = document.getElementById(id); if (el && window.Chart) new Chart(el, config); };
    const categories = (labels, values, type='doughnut') => ({type, data:{labels, datasets:[{data:values, backgroundColor:palette, borderWidth:0, hoverOffset:5}]}, options:{...base, cutout:type==='doughnut'?'65%':undefined, plugins:{...base.plugins, legend:{...base.plugins.legend, position:'bottom'}}}});
    make('productChart', {type:'bar', data:{labels:data.product.labels, datasets:[{label:'Revenue', data:data.product.values, backgroundColor:'#6886f6', borderRadius:7, maxBarThickness:34}]}, options:{...base, indexAxis:'y', plugins:{...base.plugins, legend:{display:false}, tooltip:{callbacks:{label:c=>' '+money(c.raw)}}}, scales:{x:{beginAtZero:true, grid:{color:'#edf0f6'}, ticks:{color:'#8994a8', callback:v=>'$'+Number(v).toLocaleString()}}, y:{grid:{display:false}, ticks:{color:'#64718a'}}}}});
    make('categoryChart', categories(data.categoryRevenue.labels, data.categoryRevenue.values, 'pie'));
    make('ordersChart', categories(data.categoryOrders.labels, data.categoryOrders.values));
    make('trendChart', {type:'line', data:{labels:data.trend.labels, datasets:[{label:'Revenue', data:data.trend.values, borderColor:'#6685f5', backgroundColor:'rgba(102,133,245,.12)', fill:true, tension:.36, pointRadius:3, pointBackgroundColor:'#6685f5'}]}, options:{...base, plugins:{...base.plugins, legend:{display:false}, tooltip:{callbacks:{label:c=>' '+money(c.raw)}}}, scales:{x:{grid:{display:false}, ticks:{color:'#8994a8', maxTicksLimit:8}}, y:{beginAtZero:true, grid:{color:'#edf0f6'}, ticks:{color:'#8994a8', callback:v=>'$'+Number(v).toLocaleString()}}}}});
  };
  window.BizCharts = {init};
})();
