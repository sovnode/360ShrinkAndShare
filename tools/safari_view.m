// Safari's engine for tools/safari.py: a WebKit view in a window that nobody sees. It takes one JSON object per line
// on stdin and answers each with {"value": ...} or {"error": "..."}. It ends when stdin closes.
//   safari-view WIDTH HEIGHT FIRST-SCRIPT BLOCK-RULES RULES-FOLDER
#import <AppKit/AppKit.h>
#import <WebKit/WebKit.h>

@interface TestWindow : NSWindow                 // it is never in front, but in any other window the view ignores
@end                                             // clicks and keys
@implementation TestWindow
- (BOOL)isKeyWindow { return YES; }
- (BOOL)isMainWindow { return YES; }
- (BOOL)canBecomeKeyWindow { return YES; }
@end

static TestWindow *gWindow;
static WKWebView *gView;
static CGFloat gHeight;

static void answer(id value, NSString *error) {
    NSDictionary *d = error ? @{@"error": error} : @{@"value": value ?: NSNull.null};
    NSData *line = [NSJSONSerialization dataWithJSONObject:d options:0 error:nil];
    fwrite(line.bytes, 1, line.length, stdout);
    fputc('\n', stdout);
    fflush(stdout);
}

static NSString *why(NSError *e) {
    return e.userInfo[@"WKJavaScriptExceptionMessage"] ?: e.localizedDescription;
}

static void mouse(NSString *what, CGFloat x, CGFloat y) {       // straight to the view: a hidden window keeps them
    static NSInteger n = 0;
    BOOL down = [what isEqual:@"down"], up = [what isEqual:@"up"];
    NSEvent *e = [NSEvent mouseEventWithType:down ? NSEventTypeLeftMouseDown : up ? NSEventTypeLeftMouseUp
                                                                                 : NSEventTypeLeftMouseDragged
                                    location:NSMakePoint(x, gHeight - y) modifierFlags:0
                                   timestamp:NSProcessInfo.processInfo.systemUptime windowNumber:gWindow.windowNumber
                                     context:nil eventNumber:++n clickCount:1 pressure:up ? 0 : 1];
    if (down) [gView mouseDown:e]; else if (up) [gView mouseUp:e]; else [gView mouseDragged:e];
}

static void handle(NSDictionary *c) {
    NSString *what = c[@"do"];
    CGFloat x = [c[@"x"] doubleValue], y = [c[@"y"] doubleValue];
    if ([what isEqual:@"open"]) {
        NSURL *url = [NSURL fileURLWithPath:c[@"path"]];
        [gView loadFileURL:url allowingReadAccessToURL:url];
    } else if ([what isEqual:@"loading"]) {
        return answer(@(gView.isLoading), nil);
    } else if ([what isEqual:@"eval"]) {
        [gView callAsyncJavaScript:c[@"js"] arguments:nil inFrame:nil inContentWorld:WKContentWorld.pageWorld
                 completionHandler:^(id value, NSError *e) { answer(value, e ? why(e) : nil); }];
        return;
    } else if ([what isEqual:@"key"]) {
        [gWindow sendEvent:[NSEvent keyEventWithType:[c[@"down"] boolValue] ? NSEventTypeKeyDown : NSEventTypeKeyUp
                                            location:NSZeroPoint modifierFlags:0
                                           timestamp:NSProcessInfo.processInfo.systemUptime
                                        windowNumber:gWindow.windowNumber context:nil characters:c[@"text"]
                         charactersIgnoringModifiers:c[@"text"] isARepeat:NO keyCode:[c[@"code"] intValue]]];
    } else if ([what isEqual:@"mouse"]) {
        mouse(c[@"what"], x, y);
    } else if ([what isEqual:@"wheel"]) {
        // this one belongs to no window, so its place is counted from the main screen's corner
        CGEventRef e = CGEventCreateScrollWheelEvent(NULL, kCGScrollEventUnitPixel, 1, -[c[@"dy"] intValue]);
        CGEventSetLocation(e, CGPointMake(x, NSScreen.screens.firstObject.frame.size.height - gHeight + y));
        [gView scrollWheel:[NSEvent eventWithCGEvent:e]];
        CFRelease(e);
    } else if ([what isEqual:@"screenshot"]) {
        [gView takeSnapshotWithConfiguration:nil completionHandler:^(NSImage *im, NSError *e) {
            NSData *png = im ? [[NSBitmapImageRep imageRepWithData:im.TIFFRepresentation]
                                representationUsingType:NSBitmapImageFileTypePNG properties:@{}] : nil;
            BOOL ok = [png writeToFile:c[@"path"] atomically:YES];
            answer(@(ok), ok ? nil : e ? why(e) : @"the picture could not be saved");
        }];
        return;
    } else return answer(nil, @"unknown command");
    answer(@YES, nil);
}

int main(int argc, const char *argv[]) {
    @autoreleasepool {
        if (argc != 6) return 2;
        CGFloat width = atof(argv[1]);
        gHeight = atof(argv[2]);
        [NSApplication sharedApplication];
        [NSApp setActivationPolicy:NSApplicationActivationPolicyProhibited];
        WKWebViewConfiguration *how = [WKWebViewConfiguration new];
        how.websiteDataStore = WKWebsiteDataStore.nonPersistentDataStore;
        how.mediaTypesRequiringUserActionForPlayback = WKAudiovisualMediaTypeNone;
        [how.userContentController addUserScript:[[WKUserScript alloc] initWithSource:@(argv[3])
            injectionTime:WKUserScriptInjectionTimeAtDocumentStart forMainFrameOnly:YES]];
        NSString *rules = @(argv[4]);
        WKContentRuleListStore *store = [WKContentRuleListStore storeWithURL:[NSURL fileURLWithPath:@(argv[5])]];
        [store compileContentRuleListForIdentifier:@"offline" encodedContentRuleList:rules
                                 completionHandler:^(WKContentRuleList *list, NSError *e) {
            if (!list) { answer(nil, why(e)); exit(1); }
            [how.userContentController addContentRuleList:list];
            NSRect size = NSMakeRect(0, 0, width, gHeight);
            gWindow = [[TestWindow alloc] initWithContentRect:size styleMask:NSWindowStyleMaskBorderless
                                                      backing:NSBackingStoreBuffered defer:NO];
            gWindow.releasedWhenClosed = NO;
            gView = [[WKWebView alloc] initWithFrame:size configuration:how];
            gWindow.contentView = gView;
            [gWindow setFrameOrigin:NSMakePoint(-30000, -30000)];     // far from every screen, but it has to exist
            [gWindow orderBack:nil];
            [gWindow makeFirstResponder:gView];
            answer(@"ready", nil);
            dispatch_async(dispatch_get_global_queue(QOS_CLASS_USER_INITIATED, 0), ^{
                char *line = NULL;
                size_t room = 0;
                ssize_t n;
                while ((n = getline(&line, &room, stdin)) > 0) {
                    NSDictionary *c = [NSJSONSerialization JSONObjectWithData:[NSData dataWithBytes:line length:n]
                                                                      options:0 error:nil];
                    dispatch_async(dispatch_get_main_queue(), ^{ handle(c); });
                }
                exit(0);
            });
        }];
        [NSApp run];
    }
    return 0;
}
