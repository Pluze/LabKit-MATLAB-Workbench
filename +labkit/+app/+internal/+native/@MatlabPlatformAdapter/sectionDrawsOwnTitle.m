function tf = sectionDrawsOwnTitle(obj, node)
% Class-folder implementation of MatlabPlatformAdapter.sectionDrawsOwnTitle.
    tf = true;
    if node.Kind ~= "section" || isempty(node.ChildIds)
        return
    end
    child = obj.node(node.ChildIds(1));
    if numel(node.ChildIds) > 1
        tf = child.Kind ~= "fileList" || child.Configuration.Label ~= node.Configuration.Title;
        return
    end
    tf = ~any(child.Kind == [ ...
        "plotArea", "dataTable", "statusPanel", "fileList"]);
end
