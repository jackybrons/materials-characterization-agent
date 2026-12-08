'use strict';
let sourceImage=null, imagePoints=[], extractedStudyId=null;
const pixelFields=['pixel-left','pixel-bottom','pixel-right','pixel-top','pixel-trace-x','pixel-trace-y'];
function drawImageCalibration(){
  const canvas=$('#image-canvas');if(!sourceImage)return;
  const ctx=canvas.getContext('2d');ctx.clearRect(0,0,canvas.width,canvas.height);ctx.drawImage(sourceImage,0,0);
  const radius=Math.max(4,canvas.width/130);ctx.lineWidth=Math.max(1.5,canvas.width/500);ctx.font=`${Math.max(14,canvas.width/35)}px sans-serif`;
  imagePoints.forEach(([x,y],i)=>{ctx.beginPath();ctx.arc(x,y,radius,0,Math.PI*2);ctx.strokeStyle='#c14425';ctx.stroke();ctx.fillStyle='#c14425';ctx.fillText(String(i+1),x+radius+3,y-radius);});
  if(imagePoints.length>=2){const [a,b]=imagePoints;ctx.strokeStyle='#c14425';ctx.setLineDash([6,5]);ctx.strokeRect(a[0],b[1],b[0]-a[0],a[1]-b[1]);ctx.setLineDash([]);}
  $('#calibration-status').textContent=['请点击绘图区左下角','请点击绘图区右上角','请点击原始测量谱线，选择曲线颜色','三个点已标定；填写对应坐标轴数值后提取'][imagePoints.length];
}
function invalidateImagePreview(){extractedStudyId=null;$('#digitized-preview').hidden=true;}
$('#input-kind').onchange=()=>{
  const image=$('#input-kind').value==='image';$('#image-import').hidden=!image;$('#numeric-import').hidden=image;
  $('#import-control').required=!image;$('#image-file').required=image;
  $('#submit-import').textContent=image?'提取并预览曲线':'导入并自动分峰';$('#import-error').textContent='';
};
$('#image-file').onchange=()=>{
  const file=$('#image-file').files[0];if(!file)return;
  const reader=new FileReader();reader.onload=()=>{const image=new Image();image.onload=()=>{sourceImage=image;const canvas=$('#image-canvas');canvas.width=image.width;canvas.height=image.height;imagePoints=[];pixelFields.forEach(id=>$('#'+id).value='');invalidateImagePreview();drawImageCalibration();};image.src=reader.result;};reader.readAsDataURL(file);
};
$('#image-canvas').onclick=event=>{
  if(!sourceImage)return;const canvas=event.currentTarget,rect=canvas.getBoundingClientRect();
  const point=[(event.clientX-rect.left)*canvas.width/rect.width,(event.clientY-rect.top)*canvas.height/rect.height];
  const index=Math.min(imagePoints.length,2);imagePoints[index]=point;
  $('#'+pixelFields[index*2]).value=point[0].toFixed(2);$('#'+pixelFields[index*2+1]).value=point[1].toFixed(2);
  invalidateImagePreview();drawImageCalibration();
};
$('#reset-calibration').onclick=()=>{imagePoints=[];pixelFields.forEach(id=>$('#'+id).value='');invalidateImagePreview();drawImageCalibration();};
pixelFields.forEach(id=>$('#'+id).onchange=()=>{
  imagePoints=[];for(let i=0;i<3;i++){const a=$('#'+pixelFields[i*2]).value,b=$('#'+pixelFields[i*2+1]).value;if(a==='' || b==='')break;imagePoints.push([Number(a),Number(b)]);}
  invalidateImagePreview();drawImageCalibration();
});
for(const id of ['energy-left','energy-right','intensity-bottom','intensity-top','color-tolerance'])$('#'+id).oninput=invalidateImagePreview;
for(const id of ['import-name','import-region'])$('#'+id).addEventListener('change',invalidateImagePreview);
window.importXpsImage=async event=>{
  const button=event.submitter;button.disabled=true;$('#import-error').textContent='';
  try{
    if(imagePoints.length!==3)throw new Error('请完成绘图区左下角、右上角和谱线三个点的标定');
    for(const id of ['energy-left','energy-right','intensity-bottom','intensity-top'])if($('#'+id).value==='')throw new Error('请填写结合能和强度坐标轴的四个边界数值');
    const payload=new FormData();payload.set('file',$('#image-file').files[0]);payload.set('name',$('#import-name').value);payload.set('region',$('#import-region').value);payload.set('notes',$('#import-notes').value);
    payload.set('calibration',JSON.stringify({bottom_left:imagePoints[0],top_right:imagePoints[1],trace_point:imagePoints[2],energy_left:Number($('#energy-left').value),energy_right:Number($('#energy-right').value),intensity_bottom:Number($('#intensity-bottom').value),intensity_top:Number($('#intensity-top').value),color_tolerance:Number($('#color-tolerance').value)}));
    const created=await prepareImportStudy();payload.set('sample_id',created.samples.find(s=>s.role===$('#import-role').value).id);
    const result=await api(`/api/xps/studies/${created.id}/digitizations`,{method:'POST',body:payload});extractedStudyId={studyId:created.id,digitizationId:result.id};
    $('#digitized-preview').hidden=false;$('#digitized-plot').innerHTML=spectrumSVG({x:result.curve.x,observed:result.curve.y},Math.max(260,$('#digitized-plot').clientWidth),null,{height:210,label:'图片提取曲线预览，请与原图核对'});
    $('#digitized-summary').textContent=`提取${result.digitization.extracted_points}个像素列，覆盖绘图区${(result.digitization.column_coverage*100).toFixed(1)}%。每像素对应${result.digitization.energy_per_pixel_eV.toFixed(4)} eV。请检查是否跟随原始谱线。`;
    $('#digitized-preview').scrollIntoView({block:'nearest',behavior:'smooth'});
  }catch(error){$('#import-error').textContent=error.message;}finally{button.disabled=false;}
};
$('#accept-digitized').onclick=async()=>{if(!extractedStudyId)return;try{await api(`/api/xps/digitizations/${extractedStudyId.digitizationId}/confirm`,{method:'POST'});$('#import-dialog').close();await openStudy(extractedStudyId.studyId);}catch(error){$('#import-error').textContent=error.message;}};
