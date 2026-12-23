let level="Trung bình";const $=s=>document.querySelector(s);
document.querySelectorAll(".level").forEach(b=>b.addEventListener("click",()=>{document.querySelectorAll(".level").forEach(x=>x.classList.remove("active"));b.classList.add("active");level=b.dataset.level}));
$("#count").addEventListener("input",e=>$("#countLabel").textContent=e.target.value+" câu");
function diagram(type){
 if(type==="thales")return `<svg viewBox="0 0 360 220" width="360"><path d="M180 18 L45 190 L315 190 Z" fill="#162b43" stroke="#75dfd7" stroke-width="2.5"/><path d="M112 104 L247 104" stroke="#a99aff" stroke-width="3"/><circle cx="112" cy="104" r="4" fill="#a99aff"/><circle cx="247" cy="104" r="4" fill="#a99aff"/><g fill="#e9f2ff" font-size="14"><text x="175" y="14">A</text><text x="27" y="205">B</text><text x="319" y="205">C</text><text x="98" y="98">D</text><text x="251" y="98">E</text><text x="175" y="122" fill="#b7aaff">DE ∥ BC</text></g></svg>`;
 if(type==="quad")return `<svg viewBox="0 0 360 210" width="360"><path d="M65 40 L280 40 L315 165 L100 165 Z" fill="#172c45" stroke="#6ce2d8" stroke-width="3"/><path d="M65 40 L315 165 M280 40 L100 165" stroke="#9d91ff" stroke-width="1.5" stroke-dasharray="5 5"/><g fill="#f0f5ff" font-size="15"><text x="48" y="34">A</text><text x="283" y="34">B</text><text x="319" y="181">C</text><text x="82" y="181">D</text></g></svg>`;
 if(type==="chart")return `<svg viewBox="0 0 360 205" width="360"><path d="M35 15 V170 H340" stroke="#9aabc3" stroke-width="1.5" fill="none"/><g fill="#68ded6"><rect x="60" y="90" width="36" height="80" rx="4"/><rect x="125" y="55" width="36" height="115" rx="4"/><rect x="190" y="110" width="36" height="60" rx="4"/><rect x="255" y="75" width="36" height="95" rx="4"/></g><g fill="#cbd6e8" font-size="11"><text x="61" y="188">A</text><text x="126" y="188">B</text><text x="191" y="188">C</text><text x="256" y="188">D</text></g></svg>`;
 return "";
}
function math(text){return text.replace(/\\\((.*?)\\\)/g,"<span class='formula'>$1</span>").replaceAll("\\n","<br>")}
async function generate(){
 const btn=$("#generate");btn.disabled=true;btn.innerHTML="✦ ĐANG TẠO ĐỀ..."; 
 try{const r=await fetch("/api/generate",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({level,topic:$("#topic").value,count:$("#count").value})});const data=await r.json();
 $("#questions").innerHTML=data.questions.map(q=>`<article class="question"><div class="qtop"><span>CÂU ${q.id} · ${q.topic}</span><span>${q.level.toUpperCase()}</span></div><div class="qbody">${math(q.text)}</div>${q.diagram?`<div class="diagram">${diagram(q.diagram)}</div>`:""}<textarea class="answer" placeholder="Trình bày lời giải của bạn tại đây..."></textarea></article>`).join("");
 $("#meta").textContent=`${data.questions.length} câu tự luận · Mức ${data.level} · Nguồn: ${data.source}`;$("#results").classList.remove("hidden");$("#results").scrollIntoView({behavior:"smooth"});if(window.MathJax)window.MathJax.typesetPromise();
 }catch(e){alert("Không kết nối được máy chủ. Hãy thử lại.");}finally{btn.disabled=false;btn.innerHTML="<span>✦</span> TẠO ĐỀ TỰ ĐỘNG <b>→</b>"}
}
$("#generate").addEventListener("click",generate);$("#again").addEventListener("click",generate);$("#print").addEventListener("click",()=>window.print());
