classdef LauncherDispatchSpec < matlab.unittest.TestCase
    methods (Test, TestTags = {'Contract:system', 'Env:headless'})
        function publicCatalogHasExpectedMetadata(testCase)
            root = labkittest.setup();
            catalog = labkit.app.internal.launcher.dispatch(root, "list");
            expectedPublic = publicEntryCommands(root);
            publicCatalog = catalog(catalog.Visibility == "public", :);

            testCase.verifyEqual(string(catalog.Properties.VariableNames), ...
                ["Command", "DisplayName", "Family", "Visibility", "Folder", ...
                "RelativePath", "Description", "Version", "Updated"]);
            testCase.verifyEqual(sort(publicCatalog.Command), sort(expectedPublic));
            testCase.verifyTrue(all(strlength(publicCatalog.DisplayName) > 0));
            testCase.verifyTrue(all(strlength(publicCatalog.Folder) > 0));
            testCase.verifyTrue(all(strlength(publicCatalog.Description) > 0));
            testCase.verifyTrue(all(strlength(publicCatalog.Version) > 0));
            testCase.verifyTrue(all(strlength(publicCatalog.Updated) > 0));
            privateCatalog = catalog(catalog.Visibility == "private", :);
            if ~isempty(privateCatalog)
                testCase.verifyTrue(all(strlength(privateCatalog.Command) > 0));
                testCase.verifyTrue(all(strlength(privateCatalog.DisplayName) > 0));
            end
        end

        function discoversPrivateRootsWithoutPrefixConfusion(testCase)
            root = testCase.applyFixture(matlab.unittest.fixtures.TemporaryFolderFixture).Folder;
            external = testCase.applyFixture(matlab.unittest.fixtures.TemporaryFolderFixture).Folder;
            writeEntry(root, fullfile("apps", "alpha"), "labkit_Public_app");
            writeEntry(root, fullfile("private_apps", "apps", "local"), "labkit_Local_app");
            writeEntry(external, fullfile("apps", "external"), "labkit_External_app");
            previous = getenv("LABKIT_PRIVATE_APP_ROOTS");
            cleanup = onCleanup(@() setenv("LABKIT_PRIVATE_APP_ROOTS", previous));
            setenv("LABKIT_PRIVATE_APP_ROOTS", external);

            catalog = labkit.app.internal.launcher.dispatch(root, "list");

            testCase.verifyEqual(string(catalog.Command), ...
                ["labkit_Public_app"; "labkit_External_app"; "labkit_Local_app"]);
            visibility = containers.Map(cellstr(catalog.Command), cellstr(catalog.Visibility));
            testCase.verifyEqual(string(visibility("labkit_Public_app")), "public");
            testCase.verifyEqual(string(visibility("labkit_Local_app")), "private");
            testCase.verifyEqual(string(visibility("labkit_External_app")), "private");
            clear cleanup
        end

        function discoveryFindsMatlabSourceEntries(testCase)
            root = testCase.applyFixture(matlab.unittest.fixtures.TemporaryFolderFixture).Folder;
            writeEntry(root, fullfile("apps", "source", "probe"), "labkit_Probe_app");
            catalog = labkit.app.internal.launcher.dispatch(root, "list");
            probe = catalog(catalog.Command == "labkit_Probe_app", :);
            testCase.verifyEqual(height(probe), 1);
            testCase.verifyEqual(string(probe.Version), "1.0.0");
        end

        function documentationMapsManualToOnlinePageByDefault(testCase)
            root = testCase.applyFixture(matlab.unittest.fixtures.TemporaryFolderFixture).Folder;
            writeEntry(root, fullfile("apps", "image_tools", "marker"), "labkit_Marker_app");
            manual = fullfile(root, "docs", "use", "apps", "image_tools", "marker", "README.md");
            writeText(manual, "# Marker");

            page = labkit.app.internal.launcher.dispatch(root, "documentation", "labkit_Marker_app");

            testCase.verifyEqual(string(page), ...
                "https://pluze.github.io/LabKit-MATLAB-Workbench/" + ...
                "use/apps/image_tools/marker/");
        end

        function documentationReturnsGeneratedPageWhenLocalIsRequested(testCase)
            root = testCase.applyFixture(matlab.unittest.fixtures.TemporaryFolderFixture).Folder;
            writeEntry(root, fullfile("apps", "image_tools", "marker"), "labkit_Marker_app");
            manual = fullfile(root, "docs", "use", "apps", "image_tools", "marker", "README.md");
            generated = fullfile(root, "site", "use", "apps", "image_tools", ...
                "marker", "index.html");
            writeText(manual, "# Marker");
            writeText(generated, "<html></html>");

            page = labkit.app.internal.launcher.dispatch( ...
                root, "documentation", "labkit_Marker_app", "local");

            testCase.verifyEqual(string(page), string(generated));
        end

        function documentationRejectsPrivateMissingAndUnavailableLocalPages(testCase)
            root = testCase.applyFixture(matlab.unittest.fixtures.TemporaryFolderFixture).Folder;
            writeEntry(root, fullfile("apps", "image_tools", "marker"), "labkit_Marker_app");
            writeEntry(root, fullfile("private_apps", "apps", "private", "secret"), "labkit_Secret_app");
            writeText(fullfile(root, "docs", "use", "apps", "image_tools", "marker", "README.md"), "# Marker");

            testCase.verifyError(@() labkit.app.internal.launcher.dispatch(root, "documentation", "labkit_Secret_app"), ...
                "labkit:app:internal:launcher:DocumentationUnavailable");
            testCase.verifyError(@() labkit.app.internal.launcher.dispatch( ...
                root, "documentation", "labkit_Marker_app", "local"), ...
                "labkit:app:internal:launcher:LocalDocumentationMissing");
            testCase.verifyError(@() labkit.app.internal.launcher.dispatch(root, "documentation", "labkit_Missing_app"), ...
                "labkit:app:internal:launcher:DocumentationUnavailable");
            testCase.verifyError(@() labkit.app.internal.launcher.dispatch( ...
                root, "documentation", "labkit_Marker_app", "archive"), ...
                "labkit:app:internal:launcher:InvalidInput");
        end

        function documentationButtonUsesOnlineSourceWithoutGeneratingSite(testCase)
            root = testCase.applyFixture( ...
                matlab.unittest.fixtures.TemporaryFolderFixture).Folder;
            writeEntry(root, fullfile("apps", "image_tools", "marker"), ...
                "labkit_Marker_app");
            writeText(fullfile(root, "docs", "use", "apps", "image_tools", ...
                "marker", "README.md"), "# Marker");
            cleanup = launcherGuiFixture(strings(0, 1));

            fig = labkit.app.internal.launcher.createLauncher(root,@(~) true);
            button = findall(fig, "Type", "uibutton", ...
                "Text", "Open App Guide");
            button.ButtonPushedFcn(button, []);

            testCase.verifyTrue(any(contains(launcherText(fig), ...
                "Online guide for Marker")));
            testCase.verifyFalse(isfolder(fullfile(root, "site")));
            delete(fig); delete(cleanup)
        end

        function offlineGuideBuildsOnceAndReturnsOnline(testCase)
            root = testCase.applyFixture(matlab.unittest.fixtures.TemporaryFolderFixture).Folder;
            writeEntry(root,fullfile("apps","image_tools","marker"),"labkit_Marker_app");
            writeText(fullfile(root,"docs","use","apps","image_tools","marker","README.md"),"# Marker");
            writeToolStub(root,"docs","renderLabKitDocs");
            cleanup = launcherGuiFixture("renderLabKitDocs");
            choices = containers.Map({'online','build'},{false,false});
            fig = labkit.app.internal.launcher.createLauncher(root,@(~) choices('online'),@(~) choices('build'));
            view = getappdata(fig,"labkitLauncherView");
            open = view.appDocsButton.ButtonPushedFcn;
            open([],[]);
            testCase.verifyTrue(any(contains(launcherText(fig),"generation canceled")));
            choices('build') = true;
            open([],[]);
            testCase.verifyTrue(any(contains(launcherText(fig),"Local guide for Marker")));
            choices('build') = false;
            open([],[]);
            testCase.verifyEqual(sum(contains(launcherText(fig),"Local guide for Marker")),2);
            choices('online') = true;
            testCase.assertTrue(choices('online'));
            open([],[]);
            testCase.verifyTrue(any(contains(launcherText(fig),"Online guide for Marker")));
            testCase.verifyNumElements(getappdata(groot,"fixtureToolCalls"),1);
            delete(fig); delete(cleanup)
        end

        function localDocumentationButtonOnlyRegeneratesCurrentSite(testCase)
            root = testCase.applyFixture( ...
                matlab.unittest.fixtures.TemporaryFolderFixture).Folder;
            command = "labkit_Marker_app";
            writeEntry(root, fullfile("apps", "image_tools", "marker"), ...
                command);
            writeText(fullfile(root, "docs", "use", "apps", "image_tools", ...
                "marker", "README.md"), "# Marker");
            writeToolStub(root, "docs", "renderLabKitDocs");
            cleanup = launcherGuiFixture("renderLabKitDocs");

            fig = labkit.app.internal.launcher.dispatch(root);
            button = findall(fig, "Type", "uimenu", "Text", "Doc Generation");
            button.MenuSelectedFcn(button, []);

            call = getappdata(groot, "fixtureToolCall");
            testCase.verifyEqual(string(call.name), "renderLabKitDocs");
            testCase.verifyEqual(string(call.args), string({ ...
                fullfile(root, "docs"), fullfile(root, "site")}));
            testCase.verifyTrue(any(contains(launcherText(fig), ...
                "Built 3 guide pages and 2 API pages.")));
            view = getappdata(fig,"labkitLauncherView");
            testCase.verifyEqual(string(view.reportButton.Visible),"on");
            testCase.verifyEqual(string(view.reportButton.Tooltip),string(fullfile(root,"site","index.html")));
            view.reportButton.ButtonPushedFcn(view.reportButton,[]);
            delete(fullfile(root,"site","index.html"));
            view.reportButton.ButtonPushedFcn(view.reportButton,[]);
            testCase.verifyTrue(any(contains(launcherText(fig),"Report file is unavailable")));
            testCase.verifyEqual(string(view.reportButton.Enable),"on");
            testCase.verifyEqual(string(view.reportButton.Text),"Open report");
            testCase.verifyEqual(string(fig.Pointer),"arrow");
            testCase.verifyEqual(string(button.Enable), "on");
            testCase.verifyEqual(string(fig.Pointer), "arrow");
            delete(fig); delete(cleanup)
        end

        function launcherPreservesVisualSelectionAndDoubleClickContracts(testCase)
            root = testCase.applyFixture( ...
                matlab.unittest.fixtures.TemporaryFolderFixture).Folder;
            commands = ["labkit_Alpha_app", "labkit_Beta_app"];
            writeEntry(root, fullfile("apps", "fixture", "alpha"), commands(1));
            writeEntry(root, fullfile("apps", "fixture", "beta"), commands(2));
            for command = commands
                filepath = fullfile(root, "apps", "fixture", ...
                    erase(erase(lower(command), "labkit_"), "_app"), command + ".m");
                writeLaunchProbeEntry(filepath, command);
            end
            cleanup = launcherGuiFixture(commands);

            fig = labkit.app.internal.launcher.dispatch(root);
            appTable = findall(fig, "Type", "uitable");
            buttons = [string({findall(fig,"Type","uibutton").Text}), ...
                string({findall(fig,"Type","uimenu").Text})];
            headings = string({findall(fig, "Type", "uilabel").Text});

            screen = double(get(groot, "ScreenSize"));
            testCase.verifyLessThanOrEqual(fig.Position(3), screen(3));
            testCase.verifyLessThanOrEqual(fig.Position(4), screen(4));
            if screen(3) >= 1360
                testCase.verifyEqual(fig.Position(3), 1280);
            else
                testCase.verifyGreaterThanOrEqual( ...
                    fig.Position(3), max(1, screen(3) - 100));
            end
            if screen(4) >= 840
                testCase.verifyEqual(fig.Position(4), 720);
            else
                testCase.verifyGreaterThanOrEqual( ...
                    fig.Position(4), max(1, screen(4) - 140));
            end
            testCase.verifyTrue(all(ismember( ...
                ["Applications", "Alpha", "Selected app", "Session log"], headings)));
            if ~isMATLABReleaseOlderThan("R2025a")
                testCase.verifyEqual(string(fig.Theme.BaseColorStyle), "light");
            end
            testCase.verifyEqual(string(appTable.ColumnName), [ ...
                "Package"; "Family"; "App"; "Version"; "Access"; "Updated"]);
            testCase.verifyEqual(string(appTable.Data{1, 2}), "Fixture");
            testCase.verifyEqual(string(appTable.Data{1, 3}), "Alpha");
            testCase.verifyEqual(appTable.ColumnEditable, ...
                [true false false false false false]);
            testCase.verifyTrue(all(appTable.ColumnSortable));
            testCase.verifyEqual(appTable.FontSize, 12);
            view = getappdata(fig,"labkitLauncherView");
            sidebar = view.openButton.Parent.Parent;
            catalog = appTable.Parent;
            testCase.verifyEqual(sidebar.Layout.Row,catalog.Layout.Row);
            testCase.verifyLessThan(sidebar.Layout.Column,catalog.Layout.Column);
            fig.Position(3) = max(800, fig.Position(3) - 160);
            fig.SizeChangedFcn(fig, []);
            drawnow;
            testCase.verifyEqual(string(appTable.ColumnWidth(2:3)), ["2x","3x"]);
            testCase.verifyTrue(all(ismember([ ...
                "Open Selected App", "Refresh App List", ...
                "Open App Guide", "View Launch Log", "Update to latest release…", "Update to a specific version…", ...
                "Doc Generation", "Run Code Analyzer", ...
                "Profile Selected App", "Clean Artifacts", ...
                "Package Checked"], buttons)));
            testCase.verifyFalse(any(buttons == "Open Debug"));

            invokeTableSelection(appTable, 2);
            testCase.verifyEqual(string(view.selectionTitle.Text),"Beta");
            invokeTableDoubleClick(appTable, 2);
            testCase.verifyEqual(string(getappdata( ...
                groot, "fixtureLaunchedCommand")), commands(2));
            launchSnapshot = getappdata(groot, "fixtureLaunchSnapshot");
            testCase.verifyTrue(any(contains(string(launchSnapshot.status), ...
                "Starting Beta (2/2): initializing app window")));
            testCase.verifyEqual(string(launchSnapshot.tableEnable), "off");
            testCase.verifyEqual(string(launchSnapshot.pointer), "watch");
            testCase.verifyEqual(string(launchSnapshot.openButtonText), ...
                "Starting App...");
            testCase.verifyTrue(any(contains(launcherText(fig), ...
                "Opened Beta")));
            launchLog = getappdata(fig, "labkitLauncherLog");
            testCase.verifyTrue(isfile(launchLog.file));
            events = readLauncherEvents(launchLog.file);
            eventNames = string(cellfun(@(event) event.eventName, ...
                events, "UniformOutput", false));
            testCase.verifyTrue(any(eventNames == ...
                "launcher.catalog.refresh.completed"));
            testCase.verifyTrue(all(ismember([ ...
                "launcher.app.status_presented", ...
                "launcher.app.path_prepared", ...
                "launcher.app.invocation_completed"], eventNames)));
            completedIndex = find(eventNames == ...
                "launcher.app.completed", 1, "last");
            testCase.verifyNotEmpty(completedIndex);
            testCase.verifyEqual(string( ...
                events{completedIndex}.appCommand), commands(2));
            testCase.verifyGreaterThanOrEqual( ...
                events{completedIndex}.durationSeconds, 0);
            testCase.verifyEqual(string(appTable.Enable), "on");
            testCase.verifyEqual(string(fig.Pointer), "arrow");
            openButton = findall(fig, "Type", "uibutton", ...
                "Text", "Open Selected App");
            testCase.verifyNumElements(openButton, 1);
            view = getappdata(fig, "labkitLauncherView");
            testCase.verifyEqual(view.controls.appTable.table, appTable);
            logButton = view.logButton;
            logButton.MenuSelectedFcn(logButton, []);
            logFigure = findall(groot, "Type", "figure", ...
                "Tag", "labkitLauncherLog");
            testCase.verifyNumElements(logFigure, 1);
            testCase.verifyTrue(any(contains( ...
                launcherText(logFigure), "launcher.app.completed")));
            testCase.verifyTrue(any(contains(launcherText(fig),"Opened Beta")));
            testCase.verifyFalse(any(contains(launcherText(fig),"Path:")));
            writeEntry(root, fullfile("apps","fixture","gamma"),"labkit_Gamma_app");
            view.refreshButton.ButtonPushedFcn(view.refreshButton,[]);
            testCase.verifyTrue(any(launcherText(fig) == "Added · Gamma"));
            view.refreshButton.ButtonPushedFcn(view.refreshButton,[]);
            testCase.verifyTrue(any(contains(launcherText(fig),"installed versions are unchanged")));
            for click = 1:10
                logButton.MenuSelectedFcn(logButton, []);
            end
            testCase.assertEqual(findall(groot,"Tag","labkitLauncherLog"),logFigure, ...
                "Repeated clicks must reuse the displayed log window.");
            entries = launcherText(logFigure);
            testCase.verifyEqual(nnz(contains(entries,"launcher.catalog.refresh.completed")),3);
            delete(logFigure);
            logButton.MenuSelectedFcn(logButton, []);
            reopened = findall(groot,"Tag","labkitLauncherLog");
            testCase.assertNumElements(reopened,1);
            testCase.verifyEqual(launcherText(reopened),entries);
            delete(reopened);
            delete(fig); delete(cleanup)
        end

        function versionButtonsUseTheIndependentVersionTool(testCase)
            root = testCase.applyFixture( ...
                matlab.unittest.fixtures.TemporaryFolderFixture).Folder;
            writeEntry(root, fullfile("apps", "fixture", "probe"), ...
                "labkit_Probe_app");
            writeVersionToolStub(root);
            cleanup = launcherGuiFixture("manageLabKitVersions");

            fig = labkit.app.internal.launcher.dispatch(root);
            for buttonText = ["Update to latest release…", "Update to a specific version…"]
                button = findall(fig, "Type", "uimenu", "Text", buttonText);
                button.MenuSelectedFcn(button, []);
            end

            calls = getappdata(groot, "fixtureVersionCalls");
            testCase.verifyNumElements(calls, 2);
            testCase.verifyEqual(string(cellfun( ...
                @(call) call{2}, calls, "UniformOutput", false)), ...
                ["latest", "browse"]);
            for index = 1:numel(calls)
                testCase.verifyEqual(string(calls{index}{1}), string(root));
                testCase.verifyEqual(string(calls{index}{3}), "ProgressFcn");
                testCase.verifyClass(calls{index}{4}, "function_handle");
            end
            testCase.verifyTrue(any(contains(launcherText(fig), ...
                "Opened LabKit Version Manager.")));
            view = getappdata(fig,"labkitLauncherView");
            view.refreshButton.ButtonPushedFcn(view.refreshButton,[]);
            callback = calls{2}{4};
            callback("Read release notes",0.75);
            testCase.verifyTrue(any(contains(launcherText(fig),"75%  Read release notes")));
            delete(fig); delete(cleanup)
        end

        function packageCheckboxesDriveOneMultiAppSourceCall(testCase)
            root = testCase.applyFixture( ...
                matlab.unittest.fixtures.TemporaryFolderFixture).Folder;
            commands = ["labkit_Alpha_app", "labkit_Beta_app"];
            writeEntry(root, fullfile("apps", "fixture", "alpha"), commands(1));
            writeEntry(root, fullfile("apps", "fixture", "beta"), commands(2));
            writeToolStub(root, "deployment", "packageLabKitApp");
            cleanup = launcherGuiFixture("packageLabKitApp");

            fig = labkit.app.internal.launcher.dispatch(root);
            appTable = findall(fig, "Type", "uitable");
            invokePackageEdit(appTable, 1, true);
            invokePackageEdit(appTable, 2, true);
            view = getappdata(fig,"labkitLauncherView");
            button = view.packageButton;
            testCase.verifyEqual(string(button.Text),"Package Checked (2)");
            button.ButtonPushedFcn(button, []);

            calls = getappdata(groot, "fixtureToolCalls");
            testCase.verifyNumElements(calls, 1);
            args = calls{1}.args;
            testCase.verifyEqual(sort(string(args{1})), sort(commands));
            testCase.verifyEmpty(args{2});
            testCase.verifyEqual(string(args{3}), "Root");
            testCase.verifyEqual(string(args{4}), string(root));
            testCase.verifyEqual(string(args{5}), "ProgressFcn");
            testCase.verifyClass(args{6}, "function_handle");
            delete(fig); delete(cleanup)
        end

        function checkedAppsProducePythonRequestsForBothTargets(testCase)
            root = testCase.applyFixture( ...
                matlab.unittest.fixtures.TemporaryFolderFixture).Folder;
            commands = ["labkit_Alpha_app", "labkit_Beta_app"];
            writeEntry(root, fullfile("apps", "fixture", "alpha"), commands(1));
            writeEntry(root, fullfile("apps", "fixture", "beta"), commands(2));
            writeText(fullfile(root, "tools", "python-packaging", "package_labkit_app.py"), ...
                "Synthetic builder availability fixture");
            cleanup = launcherGuiFixture(strings(0, 1));
            fig = labkit.app.internal.launcher.dispatch(root);
            testCase.addTeardown(@delete, fig);
            view = getappdata(fig, "labkitLauncherView");
            invokePackageEdit(view.appTable, 1, true);
            invokePackageEdit(view.appTable, 2, true);
            testCase.verifyEqual(string(view.packageTarget.Value), "matlab");
            testCase.verifyEqual(string(view.packageTarget.Visible), "on");
            testCase.verifyEqual(view.packageTarget.Layout.Row, 1);
            testCase.verifyEqual(view.packageButton.Layout.Row, 1);
            testCase.verifyLessThan(view.packageTarget.Layout.Column, ...
                view.packageButton.Layout.Column);
            for target = ["python", "python-runtime"]
                view.packageTarget.Value = target;
                view.packageTarget.ValueChangedFcn(view.packageTarget, []);
                testCase.verifyEqual(string(view.packageButton.Enable), "on");
                previousText = launcherText(fig);
                view.packageButton.ButtonPushedFcn(view.packageButton, []);
                text = setdiff(launcherText(fig), previousText);
                file = text(endsWith(text, ".python-package.json"));
                testCase.assertNumElements(file, 1);
                testCase.addTeardown(@delete, file);
                testCase.verifyTrue(startsWith(file, string(tempdir)));
                request = jsondecode(fileread(file));
                testCase.verifyEqual(request.schema, 1);
                testCase.verifyEqual(string(request.target), target);
                testCase.verifyEqual(sort(string({request.apps.command})), sort(commands));
                testCase.verifyTrue(all(isfolder(string({request.apps.root}))));
                quote = string(char(39));
                testCase.verifyTrue(any(contains(text, "package_labkit_app.py")));
                testCase.verifyTrue(any(contains(text, "--request " + quote + file + quote)));
                testCase.verifyTrue(any(contains(launcherText(fig), "--check-source")));
            end
            testCase.verifyFalse(isfolder(fullfile(root, "artifacts", "deployment")));
            delete(cleanup)
        end

        function structuralStartupOffersRepairButOrdinaryErrorsDoNot(testCase)
            cases = {"MATLAB:UndefinedFunction", true, "labkit_StructuralProbe_app"; "MATLAB:load:couldNotReadFile", false, "labkit_LoadProbe_app"; "fixture:InvalidInput", false, "labkit_InputProbe_app"};
            for index = 1:size(cases, 1)
                [root, cleanup] = hiddenLauncherFixture(testCase, cases{index, 1}, cases{index, 3});
                fig = labkit.app.internal.launcher.dispatch(root);
                button = findall(fig, "Type", "uibutton", "Text", "Open Selected App");
                button.ButtonPushedFcn(button, []);
                text = launcherText(fig);
                testCase.verifyTrue(any(contains(text, cases{index, 1})));
                testCase.verifyEqual(any(contains(text, ...
                    "labkit_launcher(""repair"")")), cases{index, 2});
                delete(fig); delete(cleanup)
            end
        end

        function toolButtonsAdaptExactPublicContracts(testCase)
            root = testCase.applyFixture(matlab.unittest.fixtures.TemporaryFolderFixture).Folder;
            command = "labkit_ToolProbe_app";
            writeEntry(root, fullfile("apps", "tools", "probe"), command);
            writeText(fullfile(root, "docs", "use", "apps", "tools", ...
                "probe", "README.md"), "# Tool Probe");
            tools = {
                "maintenance", "cleanLabKitArtifacts"
                "docs", "renderLabKitDocs"
                "codecheck", "runCodecheckReport"
                "profiling", "profileLabKitTarget"
                };
            for index = 1:size(tools, 1)
                writeToolStub(root, tools{index, 1}, tools{index, 2});
            end
            cleanup = launcherGuiFixture(string(tools(:, 2)));
            dottedMaintenance = fullfile(root, "tools", "maintenance", ".");
            addpath(dottedMaintenance, "-begin");
            fig = labkit.app.internal.launcher.dispatch(root);
            buttons = [ ...
                "Clean Artifacts", "Doc Generation", ...
                "Run Code Analyzer", "Profile Selected App"];
            expected = [ ...
                "cleanLabKitArtifacts", "renderLabKitDocs", ...
                "runCodecheckReport", "profileLabKitTarget"];
            for index = 1:numel(buttons)
                clear cleanLabKitArtifacts renderLabKitDocs ...
                    runCodecheckReport profileLabKitTarget
                if isappdata(groot, "fixtureToolCall")
                    rmappdata(groot, "fixtureToolCall");
                end
                button = findall(fig, "Type", "uimenu", "Text", buttons(index));
                button.MenuSelectedFcn(button, []);
                call = getappdata(groot, "fixtureToolCall");
                testCase.verifyEqual(string(call.name), expected(index));
                actual = call.args;
                switch index
                    case 1
                        testCase.verifyEqual(string(actual{1}), string(root));
                        testCase.verifyEqual(string(actual{2}), "ProgressFcn");
                        testCase.verifyClass(actual{3}, "function_handle");
                        toolFolder = fullfile(root, "tools", "maintenance");
                    case 2
                        testCase.verifyEqual(string(actual), string({ ...
                            fullfile(root, "docs"), fullfile(root, "site")}));
                        toolFolder = fullfile(root, "tools", "docs");
                    case 3
                        testCase.verifyEqual(string(actual{1}), string(root));
                        testCase.verifyEqual(string(actual{2}), "ProgressFcn");
                        testCase.verifyClass(actual{3}, "function_handle");
                        toolFolder = fullfile(root, "tools", "codecheck");
                    otherwise
                        testCase.verifyEqual(string(actual{1}), command);
                        testCase.verifyEmpty(actual{2});
                        testCase.verifyEqual(string(actual{3}), "OpenReport");
                        testCase.verifyFalse(actual{4});
                        testCase.verifyEqual(string(actual{5}), "WaitForGuiClose");
                        testCase.verifyFalse(actual{6});
                        toolFolder = fullfile(root, "tools", "profiling");
                end
                if index == 1
                    testCase.verifyEqual(sum(normalizedPathEntries() == normalizePath(toolFolder)), 1);
                else
                    testCase.verifyFalse(any(strcmp(strsplit(path, pathsep), toolFolder)));
                end
                testCase.verifyFalse(any(contains(launcherText(fig), ...
                    "failed", "IgnoreCase", true)));
            end
            delete(fig); delete(cleanup)
        end
    end
end

function writeEntry(root, relativeFolder, command)
folder = fullfile(root, relativeFolder);
mkdir(folder);
writeText(fullfile(folder, command + ".m"), "function " + command + "; end");
[~, appId] = fileparts(folder);
definitionFolder = fullfile(folder, "+" + appId);
mkdir(definitionFolder);
writeText(fullfile(definitionFolder, "definition.m"), ...
    "function value = definition; value = struct(""AppVersion"", ""1.0.0"", ""Updated"", ""2026-01-01""); end");
end

function writeText(filepath, contents)
folder = fileparts(filepath);
if exist(folder, "dir") ~= 7
    mkdir(folder);
end
file = fopen(filepath, "w", "n", "UTF-8");
cleanup = onCleanup(@() fclose(file));
fprintf(file, "%s", contents);
delete(cleanup)
end

function writeToolStub(root, area, name)
folder = fullfile(root, "tools", area); mkdir(folder);
contents = [
    "function varargout = " + name + "(varargin)"
    "call = struct(""name"", string(mfilename), ""args"", {varargin});"
    "setappdata(groot, ""fixtureToolCall"", call);"
    "calls = {};"
    "if isappdata(groot, ""fixtureToolCalls"")"
    "    calls = getappdata(groot, ""fixtureToolCalls"");"
    "end"
    "calls{end + 1} = call;"
    "setappdata(groot, ""fixtureToolCalls"", calls);"
    "if string(mfilename) == ""renderLabKitDocs"""
    "    page = fullfile(varargin{2}, ""use"", ""apps"", ""image_tools"", ""marker"", ""index.html"");"
    "    if ~isfolder(fileparts(page)), mkdir(fileparts(page)); end"
    "    file = fopen(page, ""w""); fclose(file);"
    "    page = fullfile(varargin{2}, ""index.html"");"
    "    if exist(fileparts(page), ""dir"") ~= 7, mkdir(fileparts(page)); end"
    "    file = fopen(page, ""w""); fprintf(file, ""<html></html>""); fclose(file);"
    "end"
    "if nargout > 0"
    "    switch string(mfilename)"
    "        case ""cleanLabKitArtifacts"""
    "            result = struct(""removedCount"", 0, ""errors"", strings(0,1), ""removedTargets"", strings(0,1));"
    "        case ""renderLabKitDocs"""
    "            result = struct(""pageCount"",3,""apiCount"",2,""outputRoot"",varargin{2});"
    "        case ""runCodecheckReport"""
    "            result = struct(""fileCount"",12,""issueCount"",2,""runtimeViolationCount"",0,""compatibilityRecommendationCount"",1,""hygieneViolationCount"",0,""suppressedIssueCount"",0,""htmlFile"",""report.html"");"
    "        case ""profileLabKitTarget"""
    "            varargout = {""profile.html"",struct(""functionCount"",42)}; return"
    "        case ""packageLabKitApp"""
    "            result = struct(""zipFile"", ""synthetic-package.zip"");"
    "        otherwise"
    "            result = struct();"
    "    end"
    "    varargout = cell(1, nargout);"
    "    varargout{1} = result;"
    "end"
    "end"
    ];
writeText(fullfile(folder, name + ".m"), strjoin(contents, newline));
end

function writeVersionToolStub(root)
folder = fullfile(root, "tools", "deployment");
mkdir(folder);
contents = [
    "function result = manageLabKitVersions(varargin)"
    "calls = {};"
    "if isappdata(groot, ""fixtureVersionCalls"")"
    "    calls = getappdata(groot, ""fixtureVersionCalls"");"
    "end"
    "calls{end + 1} = varargin;"
    "setappdata(groot, ""fixtureVersionCalls"", calls);"
    "result = struct(""message"", ""Version action complete."");"
    "end"
    ];
writeText(fullfile(folder, "manageLabKitVersions.m"), ...
    strjoin(contents, newline));
end

function commands = publicEntryCommands(root)
sourceEntries = dir(fullfile(root, "apps", "**", "labkit_*_app.m"));
commands = unique(erase(string({sourceEntries.name}), ".m"), "stable").';
end

function writeLaunchProbeEntry(filepath, command)
source = [
    "function " + command
    "fig = findall(groot, 'Type', 'figure', 'Tag', 'labkitLauncher');"
    "view = getappdata(fig, 'labkitLauncherView');"
    "button = findall(fig, 'Type', 'uibutton', 'Text', 'Starting App...');"
    "snapshot = struct(" + ...
        "'status', string(view.status.Value), " + ...
        "'tableEnable', view.controls.appTable.table.Enable, " + ...
        "'pointer', fig.Pointer, 'openButtonText', button.Text);"
    "setappdata(groot, 'fixtureLaunchSnapshot', snapshot);"
    "setappdata(groot, 'fixtureLaunchedCommand', mfilename);"
    "end"
    ];
writeText(filepath, join(source, newline));
end

function cleanup = launcherGuiFixture(functionNames)
previousPath = path;
functionNames = string(functionNames(:));
keys = [
    "labkitLauncherGuiTestMode"
    "fixtureLaunchedCommand"
    "fixtureLaunchSnapshot"
    "fixtureVersionCalls"
    "fixtureToolCall"
    "fixtureToolCalls"
    ];
hadValues = false(size(keys));
priorValues = cell(size(keys));
for index = 1:numel(keys)
    hadValues(index) = isappdata(groot, keys(index));
    if hadValues(index)
        priorValues{index} = getappdata(groot, keys(index));
    end
end
setappdata(groot, "labkitLauncherGuiTestMode", "hidden");
clearNamedFunctions(functionNames);
cleanup = onCleanup(@() restoreLauncherGuiFixture( ...
    previousPath, functionNames, keys, hadValues, priorValues));
end

function restoreLauncherGuiFixture( ...
        previousPath, functionNames, keys, hadValues, priorValues)
path(previousPath);
clearNamedFunctions(functionNames);
for index = 1:numel(keys)
    if hadValues(index)
        setappdata(groot, keys(index), priorValues{index});
    elseif isappdata(groot, keys(index))
        rmappdata(groot, keys(index));
    end
end
end

function clearNamedFunctions(functionNames)
for name = functionNames.'
    clear(char(name));
end
end

function values = launcherText(fig)
if isappdata(fig,"labkitLauncherView")
    view = getappdata(fig,"labkitLauncherView");
    values = string(view.status.Value(:));
    return
end
textAreas = findall(fig, "Type", "uitextarea");
chunks = cell(numel(textAreas), 1);
for index = 1:numel(textAreas)
    chunks{index} = string(textAreas(index).Value(:));
end
if isempty(chunks)
    values = strings(0, 1);
else
    values = vertcat(chunks{:});
end
end

function events = readLauncherEvents(filepath)
lines = readlines(filepath);
lines = lines(strlength(strip(lines)) > 0);
events = cell(numel(lines), 1);
for index = 1:numel(lines)
    events{index} = jsondecode(lines(index));
end
end

function invokeTableSelection(tableHandle, row)
if isprop(tableHandle, "SelectionChangedFcn") && ...
        ~isempty(tableHandle.SelectionChangedFcn)
    invokeCallback(tableHandle.SelectionChangedFcn, tableHandle, ...
        struct("Selection", [row 1]));
else
    invokeCallback(tableHandle.CellSelectionCallback, tableHandle, ...
        struct("Indices", [row 1]));
end
end

function invokeTableDoubleClick(tableHandle, row)
if isprop(tableHandle, "DoubleClickedFcn") && ...
        ~isempty(tableHandle.DoubleClickedFcn)
    callback = tableHandle.DoubleClickedFcn;
elseif isprop(tableHandle, "CellDoubleClickedFcn") && ...
        ~isempty(tableHandle.CellDoubleClickedFcn)
    callback = tableHandle.CellDoubleClickedFcn;
else
    error("fixture:MissingDoubleClickCallback", ...
        "The launcher app table has no double-click callback.");
end
invokeCallback(callback, tableHandle, struct( ...
    "Selection", [row 1], "Indices", [row 1]));
end

function invokePackageEdit(tableHandle, row, value)
tableHandle.Data{row, 1} = value;
invokeCallback(tableHandle.CellEditCallback, tableHandle, ...
    struct("Indices", [row 1], "NewData", value));
end

function invokeCallback(callback, source, event)
if isa(callback, "function_handle")
    callback(source, event);
else
    callbackFunction = callback{1};
    callbackFunction(source, event, callback{2:end});
end
end

function entries = normalizedPathEntries()
entries = string(strsplit(path, pathsep));
entries = entries(strlength(entries) > 0);
for index = 1:numel(entries)
    entries(index) = normalizePath(entries(index));
end
end

function value = normalizePath(value)
value = labkit.app.internal.filesystem.absolutePath(value);
if ispc, value = lower(value); end
end

function [root, cleanup] = hiddenLauncherFixture(testCase, identifier, command)
root = testCase.applyFixture(matlab.unittest.fixtures.TemporaryFolderFixture).Folder;
folder = fullfile(root, "apps", "fixture", "probe");
mkdir(folder); mkdir(fullfile(folder, "+probe"));
writeText(fullfile(folder, command + ".m"), ...
    "function " + command + "; error('" + identifier + "','" + identifier + "'); end");
writeText(fullfile(folder, "+probe", "definition.m"), ...
    "function value = definition; value = struct(""AppVersion"", ""1.0.0"", ""Updated"", ""2026-01-01""); end");
previousPath = path; hadMode = isappdata(groot, "labkitLauncherGuiTestMode"); priorMode = [];
if hadMode, priorMode = getappdata(groot, "labkitLauncherGuiTestMode"); end
setappdata(groot, "labkitLauncherGuiTestMode", "hidden");
cleanup = onCleanup(@() restoreHiddenLauncherFixture( ...
    previousPath, command, hadMode, priorMode));
end

function restoreHiddenLauncherFixture(previousPath, command, hadMode, priorMode)
path(previousPath); clear(command)
if hadMode, setappdata(groot, "labkitLauncherGuiTestMode", priorMode); elseif isappdata(groot, "labkitLauncherGuiTestMode"), rmappdata(groot, "labkitLauncherGuiTestMode"); end
end
