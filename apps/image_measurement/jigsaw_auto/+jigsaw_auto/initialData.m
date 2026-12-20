function p=initialData(files,reference)
p.sources=labkit.app.source.emptyRecords();
p.reference=labkit.app.source.emptyRecords();
if nargin>0
    files=string(files);
    for i=1:numel(files)
        p.sources(end+1)=labkit.app.source.record("photo"+i,"photo",files(i));
    end
end
if nargin>1 && ~isempty(reference)
    p.reference=labkit.app.source.record("art1","art",reference);
end
end
