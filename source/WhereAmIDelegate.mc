// Mode-aware input delegate for instinct3solar45mm:
//   - GPS / Select: cycles MODE 1 (World) -> MODE 2 (Country) -> MODE 3 (Settlements)
//   - Up / Down:
//       * MODE 1: pan world map left / right
//       * MODE 2: zoom in (+) / zoom out (-)
//       * MODE 3: select highlighted settlement

import Toybox.Lang;
import Toybox.WatchUi;

class WhereAmIDelegate extends WatchUi.BehaviorDelegate {

    private var _view as WhereAmIView;

    function initialize(view as WhereAmIView) {
        BehaviorDelegate.initialize();
        _view = view;
    }

    function onSelect() as Boolean {
        _view.cycleMode();
        return true;
    }

    function onPreviousPage() as Boolean {
        _view.handleUp();
        return true;
    }

    function onNextPage() as Boolean {
        _view.handleDown();
        return true;
    }
}
