function frame = installPageNavigation(obj, node, parent, pages)
% A page strip and a single shared canvas for titled workspaces.
style = obj.Appearance;
policy = labkit.app.internal.native.NativeAdapterValues.layoutPolicy();
gap = policy.ButtonGap;
sidebar = node.Kind == "workbench";
root=obj.Plan.Nodes(1);
linked=root.Configuration.LinkedPages;
if ~sidebar
    pages = obj.nodes(node.PageIds);
end
ids = string({pages.Id});
active = ids(1);
if ~sidebar && node.InitialPage ~= ""
    active = node.InitialPage;
end
if sidebar && linked
    workspace=obj.nodes(root.ChildIds);
    workspace=workspace(string({workspace.Kind})=="workspace");
    if workspace.InitialPage~=""
        active=ids(workspace.PageIds==workspace.InitialPage);
    end
end
frame = uipanel(parent, BorderType="none", AutoResizeChildren="off", BackgroundColor=style.Surface);
if sidebar
    columns = min(2,numel(ids));
    rows = ceil(numel(ids)/columns);
    parent.RowHeight = {policy.ButtonHeight*rows+gap*(rows-1),'1x'};
    bar = uigridlayout(parent,[rows columns],RowHeight=repmat({policy.ButtonHeight},1,rows), ...
        Padding=[0 0 0 0],ColumnSpacing=gap,RowSpacing=gap,BackgroundColor=parent.BackgroundColor);
    bar.Layout.Row = 1;
    frame.Layout.Row = 2;
    frame.BackgroundColor = parent.BackgroundColor;
elseif linked
    frame.UserData=active;
    canvas=frame;
    obj.SelectLinkedPage=@selectPage;
    obj.Layouts.(char(node.Id))=frame;
    return
else
    % Give the page buttons the whole workspace width, independent of header actions.
    columns = numel(ids);
    parent.RowHeight = {policy.ButtonHeight,'1x'};
    parent.RowSpacing = 0;
    frame.Layout.Row = 2;
    host = uipanel(parent,BorderType="none",BackgroundColor=style.Surface,AutoResizeChildren="off");
    host.Layout.Row = 1;
    bar = uigridlayout(host,[1 columns],RowHeight={policy.ButtonHeight}, ...
        Padding=[policy.OuterInset 0 policy.OuterInset 0], ...
        RowSpacing=gap,ColumnSpacing=gap,BackgroundColor=style.Surface);
    titles = arrayfun(@(page) string(page.Configuration.Title),pages);
    buttonWidth = max(96,24+8*max(strlength(titles)));
    split = parent.Parent;
    obj.Layouts.(char(node.Id)) = frame;
end
canvas = frame;
canvas.UserData = active;
buttons = gobjects(size(ids));
for i = 1:numel(ids)
    buttons(i) = uibutton(bar,Text=pages(i).Configuration.Title,Tag=ids(i)+".navigate", ...
        FontWeight="bold",BackgroundColor=style.Surface,Interruptible="off",BusyAction="cancel", ...
        ButtonPushedFcn=@(~,~) ...
        obj.runUserInput(@() selectPage(ids(i))));
    buttons(i).Layout.Row = ceil(i/columns);
    buttons(i).Layout.Column = mod(i-1,columns)+1;
end
paint(active,1:numel(ids));
if ~sidebar
    host.SizeChangedFcn = @(~,~) fitNavigation();
    fitNavigation();
end
    function fitNavigation()
        if ~isvalid(bar)
            return
        end
        width = obj.Figure.Position(3)-split.ColumnWidth{1}-split.ColumnWidth{2};
        available = width-2*policy.OuterInset;
        count = max(1,min(numel(ids),floor((available+gap)/(buttonWidth+gap))));
        if isequal(host.UserData,count)
            return
        end
        host.UserData = count;
        rowsNeeded = ceil(numel(ids)/count);
        parent.RowHeight = {policy.ButtonHeight*rowsNeeded+gap*(rowsNeeded-1),'1x'};
        for index = 1:numel(ids)
            buttons(index).Layout.Row = ceil(index/count);
            buttons(index).Layout.Column = mod(index-1,count)+1;
        end
        bar.ColumnWidth = repmat({'1x'},1,count);
        bar.RowHeight = repmat({policy.ButtonHeight},1,rowsNeeded);
    end
    function paint(id,indices)
        for j = indices
            if ids(j) == id
                buttons(j).FontColor = style.Primary;
                if sidebar
                    buttons(j).BackgroundColor = style.Primary;
                    buttons(j).FontColor = style.OnPrimary;
                else
                    buttons(j).BackgroundColor = style.Paper;
                end
            else
                buttons(j).FontColor = style.Muted;
                buttons(j).BackgroundColor = style.Surface;
            end
        end
    end
    function selectPage(id)
        if canvas.UserData == id
            return
        end
        previousId = canvas.UserData;
        previous = obj.component(previousId);
        selected = obj.component(id);
        if isstruct(selected.UserData) && isfield(selected.UserData,"Reflow")
            selected.UserData.Reflow();
        end
        if ~sidebar && any(cellfun(@(signal) signal.Signal == "pageChanged",node.Signals))
            obj.Runtime.applyWorkspacePage(node.Id,id);
        end
        previous.Visible = "off";
        previous.Units = "pixels";
        selected.Units = "normalized";
        selected.Position = [0 0 1 1];
        selected.Visible = "on";
        canvas.UserData = id;
        if sidebar || ~linked
            paint(id,find(ids == previousId | ids == id));
        end
        if sidebar && linked
            obj.SelectLinkedPage(workspace.PageIds(ids==id));
        end
        if isstruct(selected.UserData) && isfield(selected.UserData,"Readouts")
            for readout = reshape(selected.UserData.Readouts, 1, [])
                obj.updateReadonlyHeight(readout, readout.Value);
            end
        end
    end
end
