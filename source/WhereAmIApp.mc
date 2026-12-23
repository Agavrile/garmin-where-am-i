// Garmin Connect IQ Device App entry point for Where Am I (instinct3solar45mm).

import Toybox.Application;
import Toybox.Lang;
import Toybox.WatchUi;

class WhereAmIApp extends Application.AppBase {

    private var _view as WhereAmIView?;

    function initialize() {
        AppBase.initialize();
    }

    function onStart(state as Dictionary?) as Void {
        // GPS starts in WhereAmIView.onShow().
    }

    function onStop(state as Dictionary?) as Void {
        if (_view != null) {
            _view.stopGps();
        }
    }

    function getInitialView() as [Views] or [Views, InputDelegates] {
        var view = new WhereAmIView();
        _view = view;
        var delegate = new WhereAmIDelegate(view);
        return [view, delegate];
    }
}
