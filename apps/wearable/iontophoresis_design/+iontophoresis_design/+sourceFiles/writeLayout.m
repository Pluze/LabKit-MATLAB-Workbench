function writeLayout(path,pads)
% Write the current planar contours into a complete millimetre AC1024 file.
template=fullfile(fileparts(mfilename("fullpath")),"assets","layout-template.dxf");
lines=readlines(template,EmptyLineRule="read");
codes=str2double(strip(lines(1:2:end-1)));
values=strip(lines(2:2:end));
seed=find(codes==9 & values=="$HANDSEED",1)+1;
handle=hex2dec(values(seed));
insert=find(codes==2 & values=="ENTITIES",1)*2;
% Model-space block record owner from the template's BLOCK_RECORD table.
modelSpace=find(codes==2 & values=="*Model_Space",1);
record=find(codes(1:modelSpace)==0 & values(1:modelSpace)=="BLOCK_RECORD",1,"last");
owner=values(record+find(codes(record+1:modelSpace)==5,1));
shapes=[pads.shape];
xy=vertcat(shapes.Vertices);
bounds=[min(xy,[],1);max(xy,[],1)];
headers=["$EXTMIN","$EXTMAX"];
for k=1:2
    group=find(codes==9 & values==headers(k),1);
    lines(2*(group+(1:3)))=num([bounds(k,:) 0]);
end
viewport=find(codes==0 & values=="VPORT",1);
stop=find(codes(viewport+1:end)==0,1)+viewport;
tags=viewport:stop-1;
centre=mean(bounds,1);
aspect=str2double(values(tags(codes(tags)==41)));
height=1.2*max(diff(bounds)./[aspect 1]);
lines(2*tags(codes(tags)==12))=num(centre(1));
lines(2*tags(codes(tags)==22))=num(centre(2));
lines(2*tags(codes(tags)==40))=num(height);
entities=cell(1,sum(arrayfun(@(p) numboundaries(p.shape),pads)));
count=0;
for k=1:numel(pads)
    shape=pads(k).shape;
    for j=1:numboundaries(shape)
        if pads(k).radius>0
            [x,y]=centroid(shape);
            type="CIRCLE";
            body=["100";"AcDbCircle";"10";num(x);"20";num(y);"30";"0";"40";num(pads(k).radius)];
        else
            [x,y]=boundary(shape,j);
            xy=[repmat("10",numel(x)-1,1),num(x(1:end-1)), ...
                repmat("20",numel(y)-1,1),num(y(1:end-1))];
            type="LWPOLYLINE";
            body=["100";"AcDbPolyline";"90";string(size(xy,1));"70";"1";reshape(xy',[],1)];
        end
        count=count+1;
        entities{count}=["0";type;"5";string(dec2hex(handle));"330";owner; ...
            "100";"AcDbEntity";"8";"0";body];
        handle=handle+1;
    end
end
lines(2*seed)=string(dec2hex(handle));
output=[lines(1:insert);vertcat(entities{:});lines(insert+1:end)];
folder=fileparts(path);
if strlength(folder)==0
    folder=pwd;
end
temp=string(tempname(folder))+".dxf";
cleanup=onCleanup(@()discard(temp));
writelines(output,temp,LineEnding="\r\n");
[ok,msg]=movefile(temp,path,"f");
if ~ok
    error("iontophoresis:Export","%s",msg);
end
end

function text=num(value)
text=compose("%.17g",value);
end
function discard(path)
if isfile(path)
    delete(path);
end
end
