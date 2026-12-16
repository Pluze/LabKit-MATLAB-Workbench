function spectra = readSpectra(path)
% Decode shifts in cm^-1. Preserve source order and native intensity.
[~, stem, ext] = fileparts(string(path));
switch lower(ext)
    case {".spa",".spg"}
        spectra = omnic(path, lower(ext)==".spg");
    case {".csv",".tsv",".txt",".dat",".xlsx",".xls"}
        if ismember(lower(ext),[".xlsx",".xls"])
            cells = readcell(path);
        else
            cells = readcell(path,FileType="text");
        end
        assert(size(cells,2)>=2, "raman:Columns", "Supply shift and intensity columns.");
        numeric = cellfun(@(v) isnumeric(v) && isscalar(v) && isreal(v), cells);
        header = ~any(numeric(1,:));
        rows = 1+header:size(cells,1);
        assert(~isempty(rows) && all(numeric(rows,:),"all"), "raman:NonNumeric", ...
            "Use one optional header followed by complete numeric rows.");
        data = cell2mat(cells(rows,:));
        columns = cell(1,size(data,2)-1);
        for k = 2:size(data,2)
            name = stem;
            if header
                name = string(cells{1,k});
            elseif size(data,2)>2
                name = "Column " + k;
            end
            columns{k-1} = trace(name,data(:,1),data(:,k));
        end
        spectra = [columns{:}];
    otherwise
        error("raman:Format","Choose OMNIC Raman, delimited text or Excel.");
end
end

function item = trace(name,x,y)
assert(numel(x)>=5 && all(isfinite([x;y])) && ...
    (all(diff(x)>0) || all(diff(x)<0)), "raman:Grid", ...
    "Use at least five finite points on a strictly monotone Raman shift axis.");
if x(1)>x(end)
    x = flipud(x);
    y = flipud(y);
end
step = median(diff(x));
% Allow decimal rounding in text exports, not missing samples or warped axes.
assert(max(abs(diff(x)-step))<=0.01*step,"raman:Spacing", ...
    "Sample-based smoothing requires uniform spacing within 1 percent.");
item = struct("name",name,"x",x,"y",y);
end

function spectra = omnic(path,group)
fid = fopen(path,"r");
assert(fid>=0,"raman:Open","Cannot open spectrum.");
cleanup = onCleanup(@() fclose(fid));
% OMNIC offsets are zero-based and blocks use little-endian numeric values.
raw = fread(fid,inf,"*uint8");
bytes = numel(raw);
signature = readAt(raw,0,18,"uint8");
assert(isequal(char(signature'), 'Spectral Data File'),"raman:Signature","Invalid OMNIC signature.");
count = readAt(raw,294,1,"uint16");
blocks = cell(1,count);
pending = false;
for i = 1:count
    entry = 304+16*(i-1);
    key = readAt(raw,entry,1,"uint8");
    if ~ismember(key,[2 3 107])
        continue
    end
    start = readAt(raw,entry+2,1,"uint32");
    len = readAt(raw,entry+6,1,"uint32");
    assert(start>=304+16*count && start+len<=bytes,"raman:Bounds","Invalid OMNIC block.");
    switch key
        case 2
            assert(~pending && len>=24,"raman:Header","Incomplete OMNIC spectrum.");
            pending = true;
            name = "";
            if ~group
                name = titleAt(raw,30);
            end
            n = readAt(raw,start+4,1,"uint32");
            assert(readAt(raw,start+8,1,"uint8")==32 && readAt(raw,start+12,1,"uint8")==31, ...
                "raman:Units","Expected Raman shift and Raman intensity.");
            ends = readAt(raw,start+16,2,"single");
        case 107
            assert(pending && len>=256,"raman:Title","Invalid spectrum title block.");
            name = titleAt(raw,start);
        case 3
            assert(pending && len==4*n,"raman:Length","Invalid OMNIC intensity block.");
            x = linspace(ends(1),ends(2),n)';
            blocks{i} = trace(name,x,readAt(raw,start,n,"single"));
            pending = false;
    end
end
blocks = blocks(~cellfun(@isempty,blocks));
spectra = [blocks{:}];
assert(~pending && ~isempty(spectra) && (group || isscalar(spectra)), ...
    "raman:Group","Incomplete or unsupported OMNIC group.");
end

function name = titleAt(raw,start)
bytes = readAt(raw,start,256,"uint8");
last = find([bytes;0]==0,1)-1;
name = strip(string(char(bytes(1:last)')));
end

function v = readAt(raw,offset,n,precision)
switch precision
    case "uint8"
        width = 1;
    case "uint16"
        width = 2;
    otherwise
        width = 4;
end
last = offset+n*width;
assert(last<=numel(raw),"raman:Truncated","Truncated OMNIC file.");
v = double(typecast(raw(offset+1:last),precision));
end
