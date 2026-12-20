function [L,C,f,t,E,im,m,J,ds]=photoSolve(ds,rep,f,t,progress,advance,live)
if nargin<7,live=[];end
% Native complete-photo candidate. Independent hypotheses and global search.
if nargin<6,advance=@(~)[];end
% Accept the earlier image/mask calling convention as well.
if iscell(f),[~,f,t]=jigsaw_auto.matching.match(f,t,'arc',[]);end
progress('Recovering camera plane and cut contours');
frames=jigsaw_auto.geometry.photoFrames(ds,rep);
watch=[];
if ~isempty(live)
 live('Camera correction',frames(1).im);
 watch=@(L)live('Global search',frames(1).im,L);
end
progress('Scoring geometry, reflection-resistant color and texture');
[med,trim,arc,context,shape]=jigsaw_auto.matching.photoEvidence(frames,advance,live);
% Penalize like-on-like contacts only in proportion to geometric agreement.
[f,t,agreement]=jigsaw_auto.matching.consensusTypes(frames,f,t);
trim=trim+median(trim(isfinite(trim)))*(agreement*agreement').*(t*t'>0);
[L,trim,confidence]=jigsaw_auto.assembly.photoLayout(med,trim,arc,context,shape,f,t,progress,advance,watch);
advance(.77);progress('Checking orientation using geometry and inter-piece artwork continuity');
L=jigsaw_auto.geometry.poseRefine(L,trim,arc,context,shape,f);
[L,C,im,m,J]=jigsaw_auto.assembly.closedLoop(L,trim,f,t,arc,context,shape,frames,ds,rep,progress,advance,watch);
progress('Separating top faces, side walls and shadows');
[im,m,ds,J.faces]=jigsaw_auto.sourceFiles.topFaces(L,im,m,frames,ds,rep);
J.occupancyAfter=J.faces.after;
J.edgeConfidence=confidence;J.typeAgreement=agreement;
[~,~,~,E]=jigsaw_auto.matching.match(im,m,'arc',[]);
end
