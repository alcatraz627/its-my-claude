#!/usr/bin/osascript -l JavaScript
// Deletes or counts gcc-schedule's companion events in the Automations calendar
// through EventKit, which can remove a recurring series. Calendar.app's own
// scripting reports success on a recurring event and leaves it in place.
//
//   cal-eventkit.js count-named <name>   event series titled "[cron-…] <name>: …"
//   cal-eventkit.js delete-named <name>  delete every such series; prints the count
//   cal-eventkit.js delete-uid <uid>     delete one event or series by its uid
//   cal-eventkit.js names                each schedule name found in titles, with its series count
//   cal-eventkit.js alarm-named <name>   minutes before start of its first alarm, or 0
//
// Needs Calendar full access for the calling app (status 3); prints an error
// line and exits non-zero otherwise.
ObjC.import('EventKit');
ObjC.import('Foundation');

function run(argv) {
  const [cmd, arg] = argv;
  if (!cmd || (!arg && cmd !== 'names')) return 'usage: cal-eventkit.js count-named|delete-named <name> | delete-uid <uid>';
  if (Number($.EKEventStore.authorizationStatusForEntityType(0)) !== 3) {
    throw new Error('no full Calendar access for this app');
  }
  const store = $.EKEventStore.alloc.init;
  const cals = ObjC.unwrap(store.calendarsForEntityType(0)).filter(c => ObjC.unwrap(c.title) === 'Automations');
  if (!cals.length) return '0';

  // One master per series: occurrences of a recurring event share an external id.
  function seriesNamed(name) {
    const day = 86400;
    const from = $.NSDate.dateWithTimeIntervalSinceNow(-3 * 365 * day);
    const to = $.NSDate.dateWithTimeIntervalSinceNow(3 * 365 * day);
    const pred = store.predicateForEventsWithStartDateEndDateCalendars(from, to, $(cals));
    const seen = {};
    ObjC.unwrap(store.eventsMatchingPredicate(pred)).forEach(ev => {
      const title = ObjC.unwrap(ev.title) || '';
      // Titles read "[cron-weekly] <name>: fires…" now; older events put a spaced em dash after the name.
      if (name === '' || title.indexOf('] ' + name + ':') !== -1 || title.indexOf('] ' + name + ' —') !== -1) {
        seen[ObjC.unwrap(ev.calendarItemExternalIdentifier)] = ev;
      }
    });
    return seen;
  }

  function removeUid(uid) {
    let n = 0;
    ObjC.unwrap(store.calendarItemsWithExternalIdentifier(uid)).forEach(item => {
      // span 1 = this and future events; on the series' first item that is the whole series
      if (store.removeEventSpanCommitError(item, 1, true, null)) n++;
    });
    return n;
  }

  if (cmd === 'names') {
    // Every gcc-schedule series by the name in its title, with how many series carry it.
    const counts = {};
    Object.values(seriesNamed('')).forEach(ev => {
      const m = (ObjC.unwrap(ev.title) || '').match(/^\[cron[a-z-]*\] ([a-z][a-z0-9-]*)(?::| —| \()/);
      if (m) counts[m[1]] = (counts[m[1]] || 0) + 1;
    });
    return Object.keys(counts).sort().map(k => k + '\t' + counts[k]).join('\n');
  }
  if (cmd === 'alarm-named') {
    // Minutes before start of the first alarm on any series with this name, or 0.
    let mins = 0;
    Object.values(seriesNamed(arg)).forEach(ev => {
      const al = ObjC.unwrap(ev.alarms) || [];
      if (!mins && al.length) mins = Math.round(-Number(al[0].relativeOffset) / 60);
    });
    return String(mins > 0 ? mins : 0);
  }
  if (cmd === 'count-named') return String(Object.keys(seriesNamed(arg)).length);
  if (cmd === 'delete-named') {
    let n = 0;
    Object.keys(seriesNamed(arg)).forEach(uid => { n += removeUid(uid) ? 1 : 0; });
    return String(n);
  }
  if (cmd === 'delete-uid') return String(removeUid(arg));
  return 'unknown command: ' + cmd;
}
