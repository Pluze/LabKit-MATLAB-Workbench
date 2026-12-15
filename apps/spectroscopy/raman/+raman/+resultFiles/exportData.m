function applicationState = exportData(applicationState,callbackContext)
choice = callbackContext.chooseOutputFile(["*.csv","Raman results CSV"],pwd);
if choice.Cancelled
    return
end
session = applicationState.session;
data = raman.resultFiles.resultsTable(session.result,session.settings);
writetable(data,choice.Value,FileType="text",Delimiter=",");
callbackContext.log("info","raman.export.completed","Exported Raman spectra and peaks.");
end
