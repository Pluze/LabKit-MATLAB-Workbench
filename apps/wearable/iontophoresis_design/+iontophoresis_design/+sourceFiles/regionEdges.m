function edges = regionEdges(groups,values,codes,allValues)
% Resolve planar ACIS region edges from legacy SAT or modern ACDSDATA SAB.
if any(groups==1)
    raw=values(groups==1 | groups==3);
    tags=groups(groups==1 | groups==3);
    starts=find(tags==1);
    lines=strings(size(starts));
    for k=1:numel(starts)
        last=numel(raw);
        if k<numel(starts)
            last=starts(k+1)-1;
        end
        b=uint8(char(join(raw(starts(k):last),"")));
        escaped=find(b==94)+1;
        b(escaped(escaped<=numel(b)))=[];
        decoded=bitxor(b,uint8(95));
        decoded(b==32)=32;
        decoded(b==64)=95;
        decoded(b==95)=64;
        letters=b>=65 & b<=94;
        decoded(letters)=159-b(letters);
        lines(k)=string(char(decoded));
    end
    check(numel(lines)>=4,"Incomplete SAT header.");
    records=strip(split(join(lines(4:end)," "),"#"));
    records=regexprep(records,"^-\d+\s+","");
else
    handle=strip(values(groups==5));
    owner=find(codes==320 & strcmpi(allValues,handle));
    check(isscalar(owner),"Missing or ambiguous REGION binary modeler data.");
    last=find(codes==0 & (1:numel(codes))'>owner,1);
    part=owner:last-1;
    hex=char(join(allValues(part(codes(part)==310)),""));
    check(~isempty(hex) && mod(numel(hex),2)==0,"Invalid ACDSDATA payload.");
    bytes=uint8(hex2dec(reshape(hex,2,[])'))';
    records=binaryRecords(bytes);
end
types=extractBefore(records+" "," ");
check(nnz(types=="body")==1 && ~any(endsWith(types,"-surface") & types~="plane-surface"), ...
    "REGION must contain one planar sheet body.");
transform=eye(3);
offset=zeros(1,3);
tr=find(types=="transform");
if ~isempty(tr)
    check(isscalar(tr),"Multiple REGION body transformations.");
    numbers=sscanf(extractAfter(records(tr), regexp(char(records(tr)),'\$-?\d+\s+-?\d+\s+','end','once')),'%f');
    check(numel(numbers)>=13,"Unsupported body transform.");
    transform=reshape(numbers(1:9),3,3)'*numbers(13);
    offset=numbers(10:12)';
end
indices=find(types=="edge");
check(~isempty(indices),"REGION contains no supported edges.");
edges=cell(1,numel(indices));
for k=1:numel(indices)
    record=records(indices(k));
    refs=links(record);
    vertices=refs(types(refs)=="vertex");
    curves=refs(endsWith(types(refs),"-curve") | types(refs)=="intcurve");
    check(isscalar(curves),"Unrecognized REGION edge geometry.");
    coords=zeros(numel(vertices),3);
    for j=1:numel(vertices)
        targets=links(records(vertices(j)));
        pt=targets(types(targets)=="point");
        check(isscalar(pt),"Missing REGION vertex.");
        words=split(strip(records(pt)));
        coords(j,:)=str2double(words(end-2:end));
    end
    switch types(curves)
        case "straight-curve"
            check(size(coords,1)==2,"Straight edge requires two vertices.");
            xyz=coords;
        case "ellipse-curve"
            words=split(records(curves));
            tail=find(startsWith(words,"$"),1,"last")+1;
            geom=str2double(words(tail:tail+9));
            center=geom(1:3)';
            normal=geom(4:6)';
            major=geom(7:9)';
            minor=cross(normal,major)*geom(10);
            if isempty(coords)
                a=0;
                sweep=2*pi;
            else
                q=coords-center;
                angles=atan2(q*minor'/dot(minor,minor),q*major'/dot(major,major));
                a=angles(1);
                sense=1-2*contains(record," reversed");
                sweep=sense*mod(sense*(angles(end)-a),2*pi);
                if abs(sweep)<1e-12
                    sweep=sense*2*pi;
                end
            end
            t=linspace(a,a+sweep,max(2,ceil(256*abs(sweep)/(2*pi))+1))';
            xyz=center+cos(t)*major+sin(t)*minor;
        otherwise
            error("iontophoresis:DXF","Unsupported ACIS edge %s. Explode this REGION into planar curves.",types(curves));
    end
    xyz=xyz*transform+offset;
    check(all(isfinite(xyz),"all") && all(abs(xyz(:,3))<=1e-8),"REGION is outside the XY plane.");
    edges{k}=xyz(:,1:2);
end
end

function refs=links(record)
matches=regexp(char(record),'\$(\d+)','tokens');
refs=cellfun(@(m) str2double(m{1})+1,matches);
end

function records=binaryRecords(bytes)
check(numel(bytes)>31 && ismember(string(char(bytes(1:15))),["ACIS BinaryFile","ASM BinaryFile4"]), ...
    "Unrecognized ACIS binary signature.");
pos=32;
% Three length-prefixed header strings, then units and two tolerances.
for k=1:3
    check(bytes(pos)==7,"Invalid ACIS header.");
    pos=pos+2+double(bytes(pos+1));
end
pos=pos+27;
records=strings(1,numel(bytes));
tokens=strings(1,numel(bytes));
count=0;
nt=0;
prefix="";
while pos<=numel(bytes)
    tag=bytes(pos);
    pos=pos+1;
    switch tag
        case {7,13,14,18}
            if tag==18
                len=readValue("int32",4);
            else
                len=readValue("uint8",1);
            end
            check(len>=0 && pos+len-1<=numel(bytes),"Truncated ACIS text token.");
            token=string(char(bytes(pos:pos+len-1)));
            pos=pos+len;
            if tag==14
                prefix=prefix+token+"-";
                continue
            elseif tag==13
                token=prefix+token;
                prefix="";
                if startsWith(token,"End-of-")
                    break
                end
            end
        case {4,12,21}
            token=string(readValue("int32",4));
            if tag==12
                token="$"+token;
            end
        case {6,23}
            token=compose("%.17g",readValue("double",8));
        case {19,20}
            token=join(compose("%.17g",readValue("double",24))," ");
        case 10
            token="reversed";
        case 11
            token="forward";
        case {15,16}
            token="{}";
        case 17
            count=count+1;
            records(count)=join(tokens(1:nt)," ");
            nt=0;
            continue
        otherwise
            error("iontophoresis:DXF","Unsupported ACIS binary token %d.",tag);
    end
    nt=nt+1;
    tokens(nt)=token;
end
records=records(1:count);
    function out=readValue(type,n)
        check(pos+n-1<=numel(bytes),"Truncated ACIS record.");
        out=double(typecast(bytes(pos:pos+n-1),type));
        pos=pos+n;
    end
end

function check(ok,msg)
if ~ok
    error("iontophoresis:DXF","%s",msg);
end
end
