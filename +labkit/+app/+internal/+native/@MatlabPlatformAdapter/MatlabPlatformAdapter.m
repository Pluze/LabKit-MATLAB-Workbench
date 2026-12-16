classdef (Hidden, Sealed) MatlabPlatformAdapter < handle
    % Private semantic-plan adapter for native MATLAB UI components.
    %
    % This is deliberately not a registry API.  It owns native handles behind
    % semantic IDs and only consumes the compiled Application plan plus a
    % complete Presentation.  RuntimeKernel is its production-only caller.
    % Native callbacks call typed RuntimeKernel entry points only.  Native
    % handles stay inside this adapter and never become an App API.

    properties (Access = private)
        Header
        BrandButton
        Family (1, 1) string
        DisplayName (1, 1) string
        Appearance (1, 1) struct
        Plan (1, 1) struct
        NodeIndices (1, 1) struct
        ParentIndices (1, 1) struct
        Figure
        Components
        Axes
        Layouts
        WorkbenchControls
        WorkbenchWorkspace
        SelectLinkedPage
        Runtime
        InteractionController
        BusyLifecycle
        PlotWindows
        PriorPointer (1, 1) string = "arrow"
        ClosePrompt
        DialogFolders
        ContentHeights
        Readouts = gobjects(1,0)
        Starting (1, 1) logical = false
        StartupStarted
        StartupPanel
        StartupLabel
        LogViewer
        PannerCommitTimers
        ActiveDragSlider = []
    end

    properties (Constant, Access = private)
        % Ends a spinner burst soon enough to keep the final state responsive.
        PannerCommitQuietSeconds = 0.2
    end

    methods (Access = { ...
            ?labkit.app.internal.runtime.RuntimeKernel, ...
            ?labkit.app.internal.runtime.RuntimeContractBoundary})
        function obj = MatlabPlatformAdapter(plan, title, displayName, family)
            obj.Plan = labkit.app.internal.native.NativeAdapterValues.validatePlan(plan);
            nodeIndices = struct();
            parentIndices = struct();
            for nodeIndex = 1:numel(plan.Nodes)
                node = plan.Nodes(nodeIndex);
                nodeIndices.(char(node.Id)) = nodeIndex;
                for childId = node.ChildIds
                    parentIndices.(char(childId)) = nodeIndex;
                end
            end
            obj.NodeIndices = nodeIndices;
            obj.ParentIndices = parentIndices;
            obj.DisplayName = displayName;
            obj.Family = family;
            obj.Components = struct();
            obj.Axes = containers.Map("KeyType", "char", ...
                "ValueType", "any");
            obj.Layouts = struct();
            obj.DialogFolders = containers.Map("KeyType", "char", ...
                "ValueType", "char");
            obj.ContentHeights = struct();
            obj.PannerCommitTimers = containers.Map("KeyType", "char", ...
                "ValueType", "any");
            policy = labkit.app.internal.native.NativeAdapterValues.layoutPolicy();
            obj.Figure = uifigure(Visible="off", ...
                Name=char(string(title)), ...
                Tag="labkitApp", ...
                Position=policy.InitialFigurePosition);
            obj.Appearance = labkit.app.internal.native.lightAppearance();
            if ~isMATLABReleaseOlderThan("R2025a")
                obj.Figure.Theme = "light";
            end
            obj.PlotWindows = labkit.app.internal.native.PlotWindows();
            obj.BusyLifecycle = ...
                labkit.app.internal.native.BusyLifecycle( ...
                    obj.Figure, title, ...
                    @(view, restoreValues) ...
                    obj.restoreBusyView(view, restoreValues), ...
                    @() obj.busyInputHandles());
            obj.Starting = true;
            obj.StartupStarted = tic;
            obj.PriorPointer = string(obj.Figure.Pointer);
            obj.Figure.Pointer = "watch";
            setappdata(obj.Figure, "labkitAppBusy", true);
            obj.buildTree();
            setappdata(obj.Figure, "labkitAppLayoutChanged", ...
                @() obj.refreshReadonlySurfaces());
            obj.createStartupSurface();
            obj.startupUpdate("Preparing runtime...");
        end

        function attachRuntime(obj, runtime)
            if ~isa(runtime, "labkit.app.internal.runtime.RuntimeKernel")
                error("labkit:app:runtime:InvariantFailure", ...
                    "MATLAB platform adapter requires its RuntimeKernel.");
            end
            obj.Runtime = runtime;
            obj.Figure.CloseRequestFcn = @(~, ~) obj.requestClose();
            obj.Figure.WindowKeyPressFcn = @(~, event) obj.onKeyPress(event);
            obj.installCallbacks();
            obj.installUtilityMenus();
            targets = obj.interactionTargetAxes();
            if ~isempty(targets)
                obj.InteractionController = labkit.app.internal.native.NativeAdapterValues.interactionController( ...
                    obj.Figure, targets, ...
                    @(id, signal, value) ...
                    obj.runUserInput(@() ...
                    runtime.applyInteraction(id, signal, value)));
            end
        end

        function reconcile(obj, previous, view)
            if ~isa(view, "labkit.app.view.Snapshot")
                error("labkit:app:contract:InvalidValue", ...
                    "MATLAB platform adapter requires a Presentation value.");
            end
            try
                obj.applyView(view, previous);
            catch cause
                if isa(previous, "labkit.app.view.Snapshot")
                    try
                        obj.applyView(previous, view);
                    catch rollbackCause
                        failure = MException( ...
                            "labkit:app:runtime:InvariantFailure", ...
                            "MATLAB presentation commit and rollback both failed.");
                        failure = addCause(failure, cause);
                        failure = addCause(failure, rollbackCause);
                        throw(failure);
                    end
                end
                rethrow(cause);
            end
        end

        function close(obj)
            obj.PlotWindows.close();
            obj.cancelAllPannerCommits();
            if ~isempty(obj.LogViewer) && isvalid(obj.LogViewer)
                obj.LogViewer.close();
                obj.LogViewer = [];
            end
            if ~isempty(obj.InteractionController)
                obj.InteractionController.delete();
                obj.InteractionController = [];
            end
            obj.BusyLifecycle.close();
            if ~isempty(obj.Figure) && isvalid(obj.Figure)
                delete(obj.Figure);
            end
        end

        function value = figureForRuntime(obj)
            value = obj.Figure;
        end

        function show(obj, title)
            if ~isempty(obj.Figure) && isvalid(obj.Figure)
                obj.setWindowTitle(title);
                mode = labkit.app.internal.native.NativeAdapterValues.startupGuiMode();
                if mode == "hidden"
                    return
                end
                obj.Figure.Visible = "on";
                drawnow limitrate nocallbacks
                obj.refreshReadonlySurfaces();
                if mode == "minimized" && isprop(obj.Figure, "WindowState")
                    obj.Figure.WindowState = "minimized";
                end
            end
        end

        function setWindowTitle(obj, title)
            obj.BusyLifecycle.setWindowTitle(title);
        end

        function beginBusy(obj, message)
            if obj.Starting
                return
            end
            obj.BusyLifecycle.begin(message);
        end

        function updateBusy(obj, message)
            obj.BusyLifecycle.update(message);
        end

        function endBusy(obj, view)
            if obj.Starting
                return
            end
            obj.BusyLifecycle.finish(view);
        end

        function startupUpdate(obj, message)
            if ~obj.Starting || isempty(obj.Figure) || ~isvalid(obj.Figure)
                return
            end
            if ~isempty(obj.StartupLabel) && isvalid(obj.StartupLabel)
                obj.StartupLabel.Text = char(string(message));
            end
            if toc(obj.StartupStarted) >= 0.25 && ...
                    ~any(labkit.app.internal.native.NativeAdapterValues.startupGuiMode() == ["hidden", "minimized"])
                obj.StartupPanel.Visible = "on";
                obj.Figure.Visible = "on";
                drawnow limitrate nocallbacks
            end
        end

        function finishStartup(obj)
            if ~obj.Starting
                return
            end
            obj.Starting = false;
            if isempty(obj.Figure) || ~isvalid(obj.Figure)
                return
            end
            if ~isempty(obj.StartupPanel) && isvalid(obj.StartupPanel)
                delete(obj.StartupPanel);
            end
            obj.StartupPanel = [];
            obj.StartupLabel = [];
            obj.Figure.Pointer = char(obj.PriorPointer);
            if isappdata(obj.Figure, "labkitAppBusy")
                rmappdata(obj.Figure, "labkitAppBusy");
            end
            if labkit.app.internal.native.NativeAdapterValues.startupGuiMode() == "minimized" && ...
                    isprop(obj.Figure, "WindowState")
                obj.Figure.Visible = "on";
                obj.Figure.WindowState = "minimized";
            end
        end

        function failStartup(obj, cause)
            obj.Starting = false;
            obj.BusyLifecycle.close();
            if isempty(obj.Figure) || ~isvalid(obj.Figure)
                return
            end
            message = "Startup failed: " + labkit.app.internal.native.NativeAdapterValues.deepestCauseMessage(cause);
            if ~isempty(obj.StartupLabel) && isvalid(obj.StartupLabel)
                obj.StartupLabel.Text = char(message);
            end
            if ~isempty(obj.StartupPanel) && isvalid(obj.StartupPanel)
                obj.StartupPanel.Visible = "on";
            end
            obj.Figure.Pointer = char(obj.PriorPointer);
            if isappdata(obj.Figure, "labkitAppBusy")
                rmappdata(obj.Figure, "labkitAppBusy");
            end
            setappdata(obj.Figure, "labkitAppStartupFailure", struct( ...
                "failed", true, ...
                "message", message, ...
                "identifier", string(cause.identifier)));
            obj.Figure.CloseRequestFcn = @(~, ~) obj.close();
            drawnow limitrate nocallbacks
        end

        function alert(obj, message, title, icon)
            if nargin < 4
                icon = "error";
            end
            if string(obj.Figure.Visible) == "off" && ...
                    labkit.app.internal.native.NativeAdapterValues.startupGuiMode() == ...
                    "hidden"
                setappdata(obj.Figure, "labkitAppLastAlert", struct( ...
                    "message", string(message), "title", string(title), ...
                    "icon", string(icon)));
                return;
            end
            uialert(obj.Figure, char(string(message)), char(string(title)), ...
                Icon=char(string(icon)));
        end

        function result = chooseOption(obj, prompt, choices, title, ...
                defaultChoice, cancelChoice)
            answer = uiconfirm(obj.Figure, char(string(prompt)), ...
                char(string(title)), ...
                Options=cellstr(string(choices)), ...
                DefaultOption=char(string(defaultChoice)), ...
                CancelOption=char(string(cancelChoice)));
            result = labkit.app.dialog.Choice(string(answer));
        end

        function result = chooseInputFile(~, filters, startPath)
            filters = labkit.app.internal.native.NativeAdapterValues.dialogFilters(filters);
            [name, folder] = uigetfile(filters, "Choose input file", ...
                labkit.app.internal.native.NativeAdapterValues.dialogStartFolder( ...
                "input", startPath));
            if ~isequal(name, 0)
                labkit.app.internal.native.NativeAdapterValues.rememberDialogFolder( ...
                    "input", folder);
            end
            result = labkit.app.internal.native.NativeAdapterValues.dialogPath(name, folder);
        end

        function result = chooseInputFolder(~, startPath)
            folder = uigetdir( ...
                labkit.app.internal.native.NativeAdapterValues.dialogStartFolder( ...
                "input", startPath), "Choose input folder");
            if ~isequal(folder, 0)
                labkit.app.internal.native.NativeAdapterValues.rememberDialogFolder( ...
                    "input", folder);
            end
            result = labkit.app.internal.native.NativeAdapterValues.folderDialogPath(folder);
        end

        function result = chooseOutputFile(~, filters, startPath)
            filters = labkit.app.internal.native.NativeAdapterValues.dialogFilters(filters);
            [name, folder] = uiputfile(filters, "Choose output file", ...
                labkit.app.internal.native.NativeAdapterValues.dialogStartFolder( ...
                "output", startPath));
            if ~isequal(name, 0)
                labkit.app.internal.native.NativeAdapterValues.rememberDialogFolder( ...
                    "output", folder);
            end
            result = labkit.app.internal.native.NativeAdapterValues.dialogPath(name, folder);
        end

        function result = chooseOutputFolder(~, startPath)
            folder = uigetdir( ...
                labkit.app.internal.native.NativeAdapterValues.dialogStartFolder( ...
                "output", startPath), "Choose output folder");
            if ~isequal(folder, 0)
                labkit.app.internal.native.NativeAdapterValues.rememberDialogFolder( ...
                    "output", folder);
            end
            result = labkit.app.internal.native.NativeAdapterValues.folderDialogPath(folder);
        end
    end

    methods (Access = private)
        function createStartupSurface(obj)
            figurePosition = obj.Figure.Position;
            width = max(220, figurePosition(3) - 32);
            obj.StartupPanel = uipanel(obj.Figure, ...
                BorderType="line", Visible="off", ...
                Tag="labkitAppStartupStatus", ...
                Position=[16 12 width 34]);
            grid = uigridlayout(obj.StartupPanel, [1 1], ...
                Padding=[8 2 8 2]);
            obj.StartupLabel = uilabel(grid, ...
                Text="Building controls...", ...
                Tag="labkitAppStartupStatusLabel");
        end

        component = installPageNavigation(obj, node, parent, pages)

        buildTree(obj)

        parent = parentFor(obj, node)

        component = createComponent(obj, node, parent, inControls)

        component = createField(~, parent, config, id)

        spinner = createPanner(~, node, parent)

        first = createRangeField(~, node, parent)

        createAxes(obj, node, parent)

        table = createDataTable(obj, node, parent)

        applyView(obj, view, previous)

        apply(obj, operation)

        applyListSelection(~, component, selection)

        applyFilePaths(obj, component, paths)

        applyFileItemStatuses(~, component, statuses)

        applyTableCellSelection(~, component, selection)

        applyTableData(~, component, model)

        applyText(obj, component, value)

        applyValue(obj, component, value)

        updateReadonlyHeight(obj, component, value)

        updateContentHeight(obj, id, height)

        refreshReadonlySurfaces(obj)

        applyLimits(~, component, limits)

        applyEnabled(~, component, enabled)

        renderPlot(obj, operation)


        targets = interactionTargetAxes(obj)

        grid = installContentGrid(obj, node, component)

        placeInParent(obj, node, component)

        owner = owningNode(obj, id)

        grid = installWorkbenchLayout(obj, node, parent)

        heights = childRowHeights(obj, ids)

        height = preferredRowHeight(obj, node)

        tf = isGrowableTabChild(obj, node)

        tf = sectionDrawsOwnTitle(obj, node)

        layout = groupLayout(obj, node)

        [rows, columns] = actionGridSize(obj, node)

        selected = nodes(obj, ids)

        parent = contentParent(obj, id)

        list = createFilePanel(obj, node, parent)

        textArea = createTextPanel(obj, node, parent, config)

        installUtilityMenus(obj)

        function runUtility(obj, callback, title)
            if nargin < 3
                title = "LabKit Utility";
            end
            if obj.Starting || ~obj.BusyLifecycle.acceptInput()
                return
            end
            try
                callback();
            catch cause
                obj.alert( ...
                    labkit.app.internal.native.NativeAdapterValues.deepestCauseMessage( ...
                    cause), title);
            end
        end

        function runUserInput(obj, callback)
            if obj.Starting || ~obj.BusyLifecycle.acceptInput()
                return
            end
            callback();
        end

        restoreBusyView(obj, view, restoreValues)

        function openSessionLog(obj)
            if isempty(obj.LogViewer) || ~isvalid(obj.LogViewer) || ...
                    ~obj.LogViewer.isOpen()
                obj.LogViewer = ...
                    labkit.app.internal.diagnostics.SessionLogViewer(obj.Runtime);
            else
                obj.LogViewer.refresh();
            end
            obj.LogViewer.show();
        end

        handles = currentPlotAxes(obj)

        copySelectedPlots(obj)

        function copyMainPlots(obj)
            handles = obj.currentPlotAxes();
            if isempty(handles)
                obj.alert("The current workspace page has no plots.", ...
                    "Copy Main Plots", "info");
                return;
            end
            canvas = labkit.app.internal.native.createPlotImageFigure(handles);
            cleanup = onCleanup(@() delete(canvas));
            copygraphics(canvas, ContentType="image", Resolution=150);
        end

        function copyScreenshot(obj)
            canvas = labkit.app.internal.native.createScreenshotFigure(obj.Figure);
            cleanup = onCleanup(@() delete(canvas));
            copygraphics(canvas, ContentType="image", ...
                Resolution=get(groot, "ScreenPixelsPerInch"));
        end

        function onKeyPress(obj, event)
            if strcmp(event.Key, "escape") && ~isempty(obj.ClosePrompt) && isvalid(obj.ClosePrompt)
                obj.clearClosePrompt();
                return
            end
            modifiers = strings(1, 0);
            if isprop(event, "Modifier")
                modifiers = string(event.Modifier);
            end
            if labkit.app.internal.native.NativeAdapterValues. ...
                    handlesCloseShortcut(event.Key, modifiers)
                obj.requestClose();
            end
        end

        function requestClose(obj)
            if isempty(obj.Figure) || ~isvalid(obj.Figure)
                return
            end
            if ~isempty(obj.ClosePrompt) && isvalid(obj.ClosePrompt)
                obj.Runtime.close();
                return
            end
            style = obj.Appearance;
            message = "Choose Cancel to keep this session open.";
            if obj.BusyLifecycle.Active
                message = "An operation is in progress. Closing will end this session.";
            end
            obj.ClosePrompt = uipanel(obj.Figure, BorderType="line", ...
                HighlightColor=style.Line, BackgroundColor=style.Surface, ...
                Tag="labkitAppClosePrompt", ...
                Position=labkit.app.internal.native.NativeAdapterValues.closePromptPosition(obj.Figure));
            grid = uigridlayout(obj.ClosePrompt, [3 3], ...
                RowHeight={30,'1x',34}, ColumnWidth={'1x',84,96}, ...
                Padding=[20 16 20 16], RowSpacing=6, ColumnSpacing=8, ...
                BackgroundColor=style.Surface);
            heading = uilabel(grid, Text="Close " + obj.DisplayName + "?", FontSize=18, ...
                FontWeight="bold", FontColor=style.Text, WordWrap="on");
            heading.Layout.Column = [1 3];
            detail = uilabel(grid, Text=message, WordWrap="on", FontColor=style.Muted);
            detail.Layout.Row = 2;
            detail.Layout.Column = [1 3];
            cancelButton = uibutton(grid, Text="Cancel", BackgroundColor=style.Surface, ...
                FontColor=style.Text, ButtonPushedFcn=@(~, ~) obj.clearClosePrompt());
            cancelButton.Layout.Row = 3;
            cancelButton.Layout.Column = 2;
            closeButton = uibutton(grid, Text="Close app", BackgroundColor=style.Primary, ...
                FontColor=style.OnPrimary, ButtonPushedFcn=@(~, ~) obj.Runtime.close());
            closeButton.Layout.Row = 3;
            closeButton.Layout.Column = 3;
            drawnow nocallbacks
        end

        function clearClosePrompt(obj)
            if ~isempty(obj.ClosePrompt) && isvalid(obj.ClosePrompt)
                delete(obj.ClosePrompt);
            end
            obj.ClosePrompt = [];
        end

        installCallbacks(obj)

        function previewPanner(obj, target, value, source)
            % Update only the paired control; never rewrite the event source.
            component = obj.component(target);
            value = min(component.Limits(2), ...
                max(component.Limits(1), double(value)));
            linked = labkit.app.internal.native.NativeAdapterValues. ...
                linkedPannerSlider(component);
            if source == component && ~isempty(linked)
                linked.Value = value;
            elseif ~isempty(linked) && source == linked
                component.Value = value;
                data = component.UserData;
                if data.LiveUpdate && isempty(obj.ActiveDragSlider) && ...
                        (isempty(data.LastDragUpdate) || toc(data.LastDragUpdate) >= 0.08)
                    obj.ActiveDragSlider = linked;
                    cleanup = onCleanup(@() obj.endDragPreview());
                    obj.runUserInput(@() obj.pannerChanged(target,value));
                    % Leave time for pointer movement after a slow redraw.
                    % Mouse-up still commits the final position immediately.
                    if isvalid(component)
                        component.UserData.LastDragUpdate = tic;
                    end
                    clear cleanup
                end
            end
        end

        function endDragPreview(obj)
            obj.ActiveDragSlider = [];
        end

        function queuePannerCommit(obj, target, value)
            % Commit the leading edit now and only the latest repeated edit.
            component = obj.component(target);
            value = min(component.Limits(2), ...
                max(component.Limits(1), double(value)));
            component.Value = value;
            linked = labkit.app.internal.native.NativeAdapterValues.linkedPannerSlider(component);
            if ~isempty(linked)
                linked.Value = value;
            end
            key = char(string(target));
            startsBurst = ~isKey(obj.PannerCommitTimers, key);
            obj.cancelPannerCommit(target);
            if startsBurst
                obj.pannerChanged(target, value);
            end
            commitTimer = timer( ...
                ExecutionMode="singleShot", ...
                StartDelay=obj.PannerCommitQuietSeconds, ...
                BusyMode="drop", ...
                TimerFcn=@(~, ~) obj.commitQueuedPanner(target));
            obj.PannerCommitTimers(key) = commitTimer;
            start(commitTimer);
        end

        function pannerChanged(obj, target, value)
            obj.cancelPannerCommit(target);
            component = obj.component(target);
            value = min(component.Limits(2), ...
                max(component.Limits(1), double(value)));
            data = component.UserData;
            committed = data.CommittedValue;
            if isequaln(value, committed)
                component.Value = committed;
                linked = labkit.app.internal.native.NativeAdapterValues.linkedPannerSlider(component);
                if ~isempty(linked) && ~isequal(linked,obj.ActiveDragSlider)
                    linked.Value = committed;
                end
                return;
            end
            component.Value = value;
            linked = labkit.app.internal.native.NativeAdapterValues.linkedPannerSlider(component);
            if ~isempty(linked) && ~isequal(linked,obj.ActiveDragSlider)
                linked.Value = value;
            end
            try
                changed = obj.Runtime.applyControlValue(target, value);
                if changed
                    data = component.UserData;
                    data.CommittedValue = component.Value;
                    component.UserData = data;
                else
                    component.Value = committed;
                    if ~isempty(linked) && ~isequal(linked,obj.ActiveDragSlider)
                        linked.Value = committed;
                    end
                end
            catch cause
                component.Value = committed;
                if ~isempty(linked) && ~isequal(linked,obj.ActiveDragSlider)
                    linked.Value = committed;
                end
                rethrow(cause);
            end
        end

        function commitQueuedPanner(obj, target)
            key = char(string(target));
            if ~isKey(obj.PannerCommitTimers, key)
                return;
            end
            commitTimer = obj.PannerCommitTimers(key);
            remove(obj.PannerCommitTimers, key);
            cleanup = onCleanup(@() deleteTimer(commitTimer));
            if isempty(obj.Figure) || ~isvalid(obj.Figure)
                return;
            end
            component = obj.component(target);
            obj.runUserInput(@() obj.pannerChanged(target, component.Value));
            clear cleanup
        end

        function cancelPannerCommit(obj, target)
            key = char(string(target));
            if ~isKey(obj.PannerCommitTimers, key)
                return;
            end
            commitTimer = obj.PannerCommitTimers(key);
            remove(obj.PannerCommitTimers, key);
            deleteTimer(commitTimer);
        end

        function cancelAllPannerCommits(obj)
            if isempty(obj.PannerCommitTimers)
                return;
            end
            timers = values(obj.PannerCommitTimers);
            remove(obj.PannerCommitTimers, keys(obj.PannerCommitTimers));
            for index = 1:numel(timers)
                deleteTimer(timers{index});
            end
        end

        function handles = busyInputHandles(obj)
            % Return mutable leaf inputs without disabling visual containers.
            nodes = obj.Plan.Nodes;
            handles = cell(1, max(1, 7 * numel(nodes)));
            count = 0;
            for index = 1:numel(nodes)
                node = nodes(index);
                if ~isfield(obj.Components, char(node.Id))
                    continue
                end
                component = obj.Components.(char(node.Id));
                switch node.Kind
                    case {"button", "field", "dataTable"}
                        count = count + 1;
                        handles{count} = component;
                    case "rangeField"
                        count = count + 1;
                        handles{count} = component;
                        linked = labkit.app.internal.native.NativeAdapterValues. ...
                            linkedRangeEnd(component);
                        if ~isempty(linked)
                            count = count + 1;
                            handles{count} = linked;
                        end
                    case "slider"
                        count = count + 1;
                        handles{count} = component;
                        linked = labkit.app.internal.native.NativeAdapterValues. ...
                            linkedPannerSlider(component);
                        if ~isempty(linked)
                            count = count + 1;
                            handles{count} = linked;
                        end
                    case "fileList"
                        inputs = filePanelInputs(component);
                        handles(count + (1:numel(inputs))) = inputs;
                        count = count + numel(inputs);
                    case "plotArea"
                        linked = labkit.app.internal.native.NativeAdapterValues. ...
                            linkedPlotMode(component);
                        if ~isempty(linked)
                            inputs = num2cell(linked.UserData.Buttons);
                            handles(count + (1:numel(inputs))) = inputs;
                            count = count + numel(inputs);
                        end
                end
            end
            handles = handles(1:count);
        end

        function rangeChanged(obj, target)
            component = obj.component(target);
            rangeEnd = labkit.app.internal.native.NativeAdapterValues.linkedRangeEnd(component);
            value = [component.Value, rangeEnd.Value];
            obj.Runtime.applyControlValue(target, value);
        end

        installTableCallbacks(obj, node, component)

        function dispatchTableEdit(obj, target, component, event)
            indices = event.Indices;
            rowId = labkit.app.internal.native.NativeAdapterValues.tableLabel(component.RowName, indices(1));
            columnId = labkit.app.internal.native.NativeAdapterValues.tableLabel(component.ColumnName, indices(2));
            edit = labkit.app.event.TableCellEdit( ...
                RowIndex=indices(1), ColumnIndex=indices(2), ...
                RowId=rowId, ColumnId=columnId, ...
                PreviousValue=event.PreviousData, ...
                NewValue=labkit.app.internal.native.NativeAdapterValues.editedValue(event), Data=component.Data);
            obj.Runtime.applyTableEdit(target, edit);
        end

        installFilePanelCallbacks(obj, node, list)

        function chooseFiles(obj, target)
            config = obj.node(target).Configuration;
            startPath = obj.dialogStartFolder(target, "");
            [names, folder] = uigetfile(labkit.app.internal.native.NativeAdapterValues.dialogFilters(config.Filters), ...
                char(config.ChooseLabel), ...
                startPath, MultiSelect=labkit.app.internal.native.NativeAdapterValues.multiSelectValue(config.SelectionMode));
            if isequal(names, 0)
                return;
            end
            obj.DialogFolders(char(target)) = char(folder);
            labkit.app.internal.native.NativeAdapterValues.rememberDialogFolder( ...
                "input", folder);
            paths = string(folder) + filesep + string(names);
            if config.SelectionMode == "single"
                paths = paths(1);
            else
                existing = obj.component(target).UserData.Paths;
                paths = unique([reshape(existing, 1, []), ...
                    reshape(paths, 1, [])], "stable");
            end
            obj.Runtime.applyFileSelection(target, paths, 1:numel(paths));
        end

        function chooseFolderFiles(obj, target, recursive)
            config = obj.node(target).Configuration;
            startPath = obj.dialogStartFolder(target, "");
            folder = uigetdir(startPath, "Choose folder");
            if isequal(folder, 0)
                return
            end
            obj.DialogFolders(char(target)) = char(folder);
            labkit.app.internal.native.NativeAdapterValues.rememberDialogFolder( ...
                "input", folder);
            paths = labkit.app.internal.native.NativeAdapterValues.filesInFolder(folder, config.Filters, recursive);
            if recursive && ...
                    numel(paths) > 500
                message = sprintf([ ...
                    "Recursive scan found %d matching file(s) under:\n%s\n\n" ...
                    "Loading a very large folder may take a while. Continue?"], ...
                    numel(paths), folder);
                answer = uiconfirm(obj.Figure, message, ...
                    "Large folder scan", ...
                    Options={"Continue", "Cancel"}, ...
                    DefaultOption="Cancel", CancelOption="Cancel");
                if string(answer) ~= "Continue"
                    return
                end
            end
            existing = obj.component(target).UserData.Paths;
            paths = unique([reshape(existing, 1, []), ...
                reshape(paths, 1, [])], "stable");
            if isfinite(config.MaxFiles)
                paths = paths(1:min(numel(paths), config.MaxFiles));
            end
            obj.Runtime.applyFileSelection(target, paths, 1:numel(paths));
        end

        function removeSelectedFiles(obj, target, list)
            obj.Runtime.removeFileSelection( ...
                target, labkit.app.internal.native.NativeAdapterValues.selectedIndices(list));
        end

        function folder = dialogStartFolder(obj, target, configured)
            key = char(target);
            if isKey(obj.DialogFolders, key) && ...
                    isfolder(obj.DialogFolders(key))
                folder = obj.DialogFolders(key);
                return
            end
            folder = char(string(configured));
            if isempty(folder) || ~isfolder(folder)
                folder = labkit.app.internal.native.NativeAdapterValues.dialogStartFolder( ...
                    "input", "");
            end
        end

        function component = component(obj, id)
            key = char(id);
            if ~isfield(obj.Components, key)
                error("labkit:app:contract:UnknownReference", ...
                    "MATLAB adapter target is undeclared: %s.", id);
            end
            component = obj.Components.(key);
        end

        function node = node(obj, id)
            if isfield(obj.NodeIndices,id)
                node = obj.Plan.Nodes(obj.NodeIndices.(id));
            else
                node = obj.Plan.Nodes([]);
            end
        end
    end
end

function deleteTimer(value)
if isempty(value) || ~isvalid(value)
    return;
end
try
    stop(value);
catch
end
delete(value);
end

function handles = filePanelInputs(list)
handles = cell(1, 7);
handles{1} = list;
count = 1;
if ~isprop(list, "UserData") || ~isstruct(list.UserData)
    return
end
names = ["Choose", "Folder", "RecursiveFolder", "Remove", "Clear", "SelectAll"];
for name = names
    field = char(name);
    if isfield(list.UserData, field) && ~isempty(list.UserData.(field))
        count = count + 1;
        handles{count} = list.UserData.(field);
    end
end
handles = handles(1:count);
end
