// Proves a screen nobody sees can show a moving window and have every frame recorded,
// and that a planted 200 ms freeze is caught. Also writes the recording as a video.
#import <AppKit/AppKit.h>
#import <ScreenCaptureKit/ScreenCaptureKit.h>
#import <AVFoundation/AVFoundation.h>
#import <QuartzCore/QuartzCore.h>
@interface CGVirtualDisplayDescriptor : NSObject
@property(retain) dispatch_queue_t queue; @property(retain) NSString *name;
@property unsigned maxPixelsWide, maxPixelsHigh, productID, vendorID, serialNum; @property CGSize sizeInMillimeters;
@end
@interface CGVirtualDisplayMode : NSObject
- (instancetype)initWithWidth:(unsigned)w height:(unsigned)h refreshRate:(double)r;
@end
@interface CGVirtualDisplaySettings : NSObject
@property(retain) NSArray *modes; @property unsigned hiDPI;
@end
@interface CGVirtualDisplay : NSObject
@property(readonly) CGDirectDisplayID displayID;
- (instancetype)initWithDescriptor:(id)d; - (BOOL)applySettings:(id)s;
@end
static NSMutableArray *times; static AVAssetWriter *writer; static AVAssetWriterInput *input; static BOOL began;
@interface Out : NSObject <SCStreamOutput> @end
@implementation Out
- (void)stream:(SCStream*)s didOutputSampleBuffer:(CMSampleBufferRef)b ofType:(SCStreamOutputType)t {
  NSArray *a = (__bridge NSArray*)CMSampleBufferGetSampleAttachmentsArray(b, NO);
  if ([a.firstObject[SCStreamFrameInfoStatus] intValue] != SCFrameStatusComplete) return;
  CMTime p = CMSampleBufferGetPresentationTimeStamp(b);
  if (!began) { began = YES; [writer startWriting]; [writer startSessionAtSourceTime:p]; }
  if (input.readyForMoreMediaData) [input appendSampleBuffer:b];
  @synchronized(times) { [times addObject:@(CMTimeGetSeconds(p))]; }
}
@end
static void spin(double s) { [[NSRunLoop mainRunLoop] runUntilDate:[NSDate dateWithTimeIntervalSinceNow:s]]; }
int main(int argc, char **argv) { @autoreleasepool {
  setbuf(stdout, NULL);
  printf("recording allowed: %d\n", CGPreflightScreenCaptureAccess());
  if (!CGPreflightScreenCaptureAccess()) return 2;
  [NSApplication sharedApplication]; [NSApp setActivationPolicy:NSApplicationActivationPolicyAccessory];
  CGDirectDisplayID before = CGMainDisplayID();
  CGVirtualDisplayDescriptor *d = [NSClassFromString(@"CGVirtualDisplayDescriptor") new];
  d.queue = dispatch_get_main_queue(); d.name = @"sb-probe"; d.maxPixelsWide = 2400; d.maxPixelsHigh = 2400;
  d.sizeInMillimeters = CGSizeMake(300, 300); d.productID = 0x5b; d.vendorID = 0x5b; d.serialNum = 1;
  CGVirtualDisplay *v = [[NSClassFromString(@"CGVirtualDisplay") alloc] initWithDescriptor:d];
  CGVirtualDisplaySettings *st = [NSClassFromString(@"CGVirtualDisplaySettings") new]; st.hiDPI = 1;
  st.modes = @[[[NSClassFromString(@"CGVirtualDisplayMode") alloc] initWithWidth:1200 height:1200 refreshRate:60]];
  BOOL ok = [v applySettings:st];
  printf("virtual display: %d id %u\n", ok, v.displayID);
  if (!v.displayID) return 3;
  spin(1.5);
  CGRect r = CGDisplayBounds(v.displayID);
  printf("bounds %.0f,%.0f %.0fx%.0f main display unchanged: %d\n", r.origin.x, r.origin.y, r.size.width, r.size.height, before == CGMainDisplayID());
  // AppKit counts up from the bottom of the main screen, CoreGraphics down from its top
  NSRect on = NSMakeRect(r.origin.x, CGDisplayBounds(CGMainDisplayID()).size.height - r.origin.y - r.size.height, r.size.width, r.size.height);
  NSWindow *w = [[NSWindow alloc] initWithContentRect:NSInsetRect(on, 200, 200) styleMask:NSWindowStyleMaskBorderless backing:NSBackingStoreBuffered defer:NO];
  w.backgroundColor = NSColor.whiteColor; w.contentView.wantsLayer = YES;
  CALayer *box = [CALayer layer]; box.frame = CGRectMake(0, 300, 80, 80); box.backgroundColor = NSColor.redColor.CGColor;
  [w.contentView.layer addSublayer:box];
  w.level = NSFloatingWindowLevel; w.collectionBehavior = NSWindowCollectionBehaviorCanJoinAllSpaces; [w setFrame:NSInsetRect(on, 200, 200) display:YES]; [w orderFrontRegardless]; spin(0.5);
  printf("window at %s, on the unseen screen: %d, showing: %d\n", NSStringFromRect(w.frame).UTF8String, [w.screen.deviceDescription[@"NSScreenNumber"] unsignedIntValue] == v.displayID, (w.occlusionState & NSWindowOcclusionStateVisible) != 0);
  __block SCWindow *sd = nil; __block BOOL done = NO;
  [SCShareableContent getShareableContentWithCompletionHandler:^(SCShareableContent *c, NSError *e) {
    for (SCWindow *x in c.windows) if (x.windowID == (CGWindowID)w.windowNumber) sd = x;
    if (e) printf("content error %s\n", e.description.UTF8String);
    done = YES; }];
  for (int i = 0; i < 50 && !done; i++) spin(0.1);
  if (!sd) { printf("recorder cannot see the window\n"); return 5; }
  times = [NSMutableArray new];
  if (argc > 1) {
    NSURL *u = [NSURL fileURLWithPath:@(argv[1])]; [NSFileManager.defaultManager removeItemAtURL:u error:nil];
    writer = [AVAssetWriter assetWriterWithURL:u fileType:AVFileTypeMPEG4 error:nil];
    input = [AVAssetWriterInput assetWriterInputWithMediaType:AVMediaTypeVideo outputSettings:@{AVVideoCodecKey:AVVideoCodecTypeH264, AVVideoWidthKey:@1200, AVVideoHeightKey:@1200}];
    input.expectsMediaDataInRealTime = YES; [writer addInput:input];
  }
  SCStreamConfiguration *c = [SCStreamConfiguration new]; c.width = 1200; c.height = 1200; c.showsCursor = NO; c.minimumFrameInterval = kCMTimeZero; c.queueDepth = 8;
  SCStream *s = [[SCStream alloc] initWithFilter:[[SCContentFilter alloc] initWithDesktopIndependentWindow:sd] configuration:c delegate:nil];
  Out *o = [Out new]; dispatch_queue_t q = dispatch_queue_create("f", 0);
  [s addStreamOutput:o type:SCStreamOutputTypeScreen sampleHandlerQueue:q error:nil];
  [s startCaptureWithCompletionHandler:^(NSError *x) { if (x) printf("start error %s\n", x.description.UTF8String); }];
  spin(1);
  @synchronized(times) { [times removeAllObjects]; }
  spin(1);
  printf("still window, 1 s: %lu new frames\n", times.count);
  @synchronized(times) { [times removeAllObjects]; }
  __block int n = 0;
  NSTimer *t = [NSTimer scheduledTimerWithTimeInterval:1/60.0 repeats:YES block:^(NSTimer *x) {
    n++; [CATransaction begin]; [CATransaction setDisableActions:YES]; box.frame = CGRectMake((n * 4) % 700, 300, 80, 80); [CATransaction commit];
    if (n == 90) usleep(200000); }];
  spin(3); [t invalidate];
  double worst = 0; int over = 0; NSArray *f; @synchronized(times) { f = times.copy; }
  for (NSUInteger i = 1; i < f.count; i++) { double g = [f[i] doubleValue] - [f[i-1] doubleValue]; if (g > worst) worst = g; if (g > 0.034) over++; }
  printf("moving window, 3 s: %lu frames, longest gap %.0f ms, gaps over 34 ms: %d\n", f.count, worst * 1000, over);
  __block BOOL stopped = NO; [s stopCaptureWithCompletionHandler:^(NSError *x) { stopped = YES; }];
  for (int i = 0; i < 30 && !stopped; i++) spin(0.1);
  if (writer) { __block BOOL fin = NO; [input markAsFinished]; [writer finishWritingWithCompletionHandler:^{ fin = YES; }];
    for (int i = 0; i < 50 && !fin; i++) spin(0.1); printf("video written: %d\n", writer.status == AVAssetWriterStatusCompleted); }
} return 0; }
