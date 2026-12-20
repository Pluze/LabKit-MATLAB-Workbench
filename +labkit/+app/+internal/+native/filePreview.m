function filePreview(list)
% Render one selected source on demand. Never pass preview pixels to the App.
    d = list.UserData;
    if ~isstruct(d) || ~isfield(d,"Toggle")
        return
    end
    loaded = ~isempty(d.Paths);
    d.Toggle.Visible = loaded;
    active = loaded && d.Toggle.Value;
    list.Visible = ~d.Compact && loaded && ~active;
    if d.Compact
        d.Status.Visible = ~active;
    end
    d.Preview.Visible = active;
    d.Toggle.Text = "Preview";
    if ~active
        d.Preview.Icon = "";
        return
    end
    if d.Compact
        d.Toggle.Text = "Name";
    else
        d.Toggle.Text = "List";
    end
    rows = labkit.app.internal.native.NativeAdapterValues.selectedIndices(list);
    if isempty(rows)
        rows = 1;
    end
    path = d.Paths(rows(1));
    [~,stem,ext] = fileparts(path);
    name = stem + ext;
    detail = "";
    icon = "";
    if isfile(path)
        info = dir(path);
        if isscalar(info)
            detail = string(info.bytes) + " B";
            try
                [icon,detail] = inspectFile(path,lower(ext),detail);
            catch
                % A failed decoder must leave the source available for selection.
                detail = "Unreadable · " + detail;
            end
        end
    else
        detail = "Unavailable";
    end
    group = "";
    if ~d.Compact && ~isempty(regexp(stem,'\d+$','once'))
        [~,names,types] = fileparts(d.Paths);
        count = nnz(regexprep(names,'\d+$','')==regexprep(stem,'\d+$','') & strcmpi(types,ext));
        if count>1
            group = "Similar names · " + count;
        end
    end
    d.Preview.Tooltip = join([path detail group],newline);
    if strlength(name)>25
        name = extractBefore(name,14)+"…"+extractAfter(name,strlength(name)-10);
    end
    lines = [name detail group];
    d.Preview.Text = join(lines(lines~=""),newline);
    d.Preview.Icon = icon;
end

function [icon,detail] = inspectFile(path,ext,bytes)
    icon = "";
    detail = bytes;
    if ismember(ext,[".png",".jpg",".jpeg",".bmp",".tif",".tiff",".gif"])
        info = imfinfo(path);
        detail = info(1).Width+" × "+info(1).Height;
        if numel(info)>1 || info.Width*info.Height>16000000
            detail = detail+" · "+numel(info)+" frames";
            return
        end
        [pixels,map] = imread(path);
        scale = min([1,42/info.Height,84/info.Width]);
        rgb = pixels(round(linspace(1,info.Height,max(1,round(info.Height*scale)))), ...
            round(linspace(1,info.Width,max(1,round(info.Width*scale)))),:);
        if ~isempty(map)
            rgb = ind2rgb(rgb,map);
        elseif ismatrix(rgb)
            rgb = repmat(rgb,1,1,3);
        end
        if isa(rgb,'uint16')
            rgb = uint8(double(rgb)/257);
        end
        if size(rgb,3)==3
            icon = rgb;
        end
        return
    end
    f = fopen(path,'rb');
    if f<0
        detail = "Unreadable · "+bytes;
        return
    end
    closeFile = onCleanup(@()fclose(f));
    data = fread(f,8193,'*uint8')';
    % Inspect signatures without loading variables, documents or archives.
    signatures = {uint8('MATLAB '),uint8('%PDF-'),uint8([137 72 68 70 13 10 26 10]), ...
        uint8('RIFF'),uint8([80 75 3 4]),uint8([31 139])};
    formats = ["MAT","PDF","HDF5","RIFF","ZIP","GZIP"];
    for k=1:numel(signatures)
        prefix=signatures{k};
        if numel(data)>=numel(prefix) && isequal(data(1:numel(prefix)),prefix)
            detail=formats(k)+" · "+bytes;
            return
        end
    end
    if isempty(data) || any(data<32 & ~ismember(data,[9 10 13]))
        return
    end
    lines = strip(splitlines(string(native2unicode(data,'UTF-8'))));
    if numel(data)>8192
        lines(end)=[];
    end
    lines = lines(lines~="");
    if isempty(lines),return,end
    detail = extractBefore(lines(1),min(25,strlength(lines(1))+1));
    % Show a consistent column in file order. Never bridge missing samples.
    values = nan(80,1);
    n = 0;
    col = 0;
    for k=1:min(numel(lines),81)
        line = regexprep(char(lines(k)),' *([,;\t]) *','$1');
        tokens = regexp(line,'[,;\t]| +','split');
        row = str2double(tokens);
        if k==1 && any(~isfinite(row)),continue,end
        if n==0,col=min(2,numel(row));end
        if numel(row)<col || ~isreal(row) || any(~isfinite(row(1:col))),break,end
        n=n+1;
        values(n)=row(col);
        if n==80,break,end
    end
    if n<4,return,end
    v=values(1:n);
    span=max(v)-min(v);
    if ~isfinite(span),return,end
    if span==0
        y=21*ones(1,80);
    else
        y=40-round(37*interp1(1:n,(v-min(v))/span,linspace(1,n,80)));
    end
    icon=repmat(reshape(uint8([237 246 252]),1,1,3),42,80);
    for x=1:80
        pair=y(max(1,x-1):x);
        icon(min(pair):max(pair)+1,x,:)=repmat(reshape(uint8([13 95 155]),1,1,3),max(pair)-min(pair)+2,1);
    end
    detail="Column "+col+" · "+n+" rows";
end
