// ins-stitch (360 Shrink and Share 1.5, macOS): stitches an Insta360 .insv clip into a 2:1 equirectangular MP4
// with INSCoreMedia, the media part of Insta360's iOS SDK, relabeled for Mac Catalyst. A command-line program,
// like the Windows SDK's MediaSDKTest.exe, so the app can run it. Built by tools/make_mac_insta360.py from the
// user's own copy of the SDK; the SDK itself is Insta360's and is never part of this repository.
//
//   ins-stitch IN.insv [IN_10.insv] -o OUT.mp4 [--width 7680] [--height 3840] [--bitrate MBPS]
//              [--stitch dynamic|optflow|aiflow] [--model DIR.mlmodelc] [--stab off|still|zdir|full]
//              [--protect N] [--denoise] [--colorplus] [--colorfusion] [--8bit] [--start MS] [--end MS]
//              [--log FILE]
//
// --stab: off = no stabilisation; still = locked direction (direction lock); zdir = level horizon, follows the
// camera's heading (the SDK's default, FlowState); full = full-directional.
// --protect: lens guard / case bits (INSOffsetConvertOptions; 0 = none; left out = the SDK's default).
// The output is 10-bit H.265 unless --8bit: INSCoreMedia writes 8-bit as H.264, which at 8K took 3 times as long
// (M1 Pro, 2026-12-15: 34 s against 101-111 s for a 16 s X6 clip).
// Prints "info ...", "progress 0.123" and finally "done" (exit 0) or "error CODE MESSAGE" (exit 1+).
//
// Photos (1.6): ins-stitch IN.insp -o OUT.jpg [--width 15520] [--height 7760] [--stitch ...] [--model ...]
// stitches one Insta360 photo with INSExportImageSimplify (no stabilisation, no bit depth; the JPEG comes out
// without the photo's EXIF, which the app copies over afterwards).
#import <Foundation/Foundation.h>

// Only what is used, declared here: the framework's own headers need GLKit, which Mac Catalyst has no headers for.
typedef NS_ENUM(NSInteger, INSExporter2State) {
    INSExporter2StateError = -1, INSExporter2StateComplete = 0, INSExporter2StateCancel = 1,
    INSExporter2StateInterrupt = 2, INSExporter2StateDisconnect = 3, INSExporter2StateInitError = 4,
};
@class INSExporter2Manager;
@protocol INSRExporter2ManagerDelegate <NSObject>
- (void)exporter2Manager:(INSExporter2Manager *)manager progress:(float)progress;
- (void)exporter2Manager:(INSExporter2Manager *)manager state:(INSExporter2State)state error:(nullable NSError *)error;
- (void)exporter2Manager:(INSExporter2Manager *)manager correctOffset:(NSString *)correctOffset errorNum:(int)errorNum
                totalNum:(int)totalNum clipIndex:(int)clipIndex type:(NSString *)type;
@end

@interface INSExportSimplify : NSObject
@property (nonatomic) int width;
@property (nonatomic) int height;
@property (nonatomic) double fps;
@property (nonatomic) NSInteger bitrate;
@property (nonatomic, strong) id<INSRExporter2ManagerDelegate> exportManagedelegate;
@property (nonatomic) BOOL colorFusion;
@property (nonatomic) NSInteger renderType;
@property (nonatomic) NSInteger stabMode;
@property (nonatomic) NSInteger opticalFlowType;
@property (nonatomic) NSString *aiStitchPath;
@property (nonatomic) NSUInteger protectType;
@property (nonatomic) double startTimeMs;
@property (nonatomic) double endTimeMs;
@property (nonatomic) BOOL enableDenoise;
@property (nonatomic) BOOL colorPlus;
@property (nonatomic) NSString *assetCachePath;
@property (nonatomic) BOOL bitDepth10Export;
- (instancetype)initWithURLs:(NSArray<NSURL *> *)urls outputUrl:(NSURL *)outputUrl;
- (nullable NSError *)start;
- (void)cancel;
- (void)shutDown;
- (id)updateParam;                   // private: fills its render model (INSRenderModelType) before the export
@end

// INSExportSimplify ignores its own opticalFlowType / aiStitchPath (INSCoreMedia 1.11.3): the stitching that is
// really used is set on its render model (an INSRenderModelType, as in Insta360's player). Exporter sets those
// right after the exporter's own updateParam, so they are what the export uses.
@interface Exporter : INSExportSimplify
@property (nonatomic, copy) NSDictionary<NSString *, id> *renderSettings;
@end

@implementation Exporter
- (void)applyRenderSettings {
    id rm = [self valueForKey:@"renderModelType"];
    for (NSString *k in self.renderSettings)
        [rm setValue:self.renderSettings[k] forKey:k];
}
- (id)updateParam {
    id r = [super updateParam];
    [self applyRenderSettings];
    return r;
}
@end

@interface INSExportImageSimplify : NSObject
@property (nonatomic) int width;
@property (nonatomic) int height;
@property (nonatomic) NSInteger renderType;
@property (nonatomic) NSInteger opticalFlowType;
@property (nonatomic) NSString *aiStitchPath;
@property (nonatomic) NSArray<NSURL *> *urls;
@property (nonatomic) NSString *assetCachePath;
@property (nonatomic) NSUInteger protectType;
@property (nonatomic) BOOL colorPlus;
@property (nonatomic) BOOL colorFusion;
- (nullable id)exportImageWithInputUrl:(NSURL *)input outputUrl:(NSURL *)output;   // nil when it worked
@end

@interface INSVideoAsset : NSObject
- (instancetype)initWithPath:(NSString *)path cacheDir:(nullable NSString *)cacheDir option:(NSInteger)option;
- (nullable NSError *)open;
- (size_t)getVideoBitDepth;
@end

@interface INSRegisterLogCallback : NSObject
+ (instancetype)shareInstance;
- (void)configLogKind:(NSInteger)kind minLogLevel:(NSInteger)level optionalFullFilePath:(nullable NSString *)path;
@end

// The SDK uses a clip's address as its plain path in some places and decodes it in others: "My%20trip" was not found
// where the folder is "My trip", and "50%" made it crash. So the address it gets is the plain path in both.
@interface PlainAddress : NSURL
@end
@implementation PlainAddress
- (NSString *)absoluteString { return self.path; }
- (NSString *)urlNSString { return self.path; }                      // the SDK's own addition to NSURL
@end

enum { kDisplayPlaneStitch = 11 };                                   // INSDisplayTypePlaneStitch: 2:1 equirect
enum { kDynamicStitchVideo = 2 };                                    // INSDynamicStitchTypeDynamicVideo
enum { kFlowLevelSlow = 2 };                                         // INSOpticalFlowResolutionLevelSlow
enum { kFlowDynamic = 0, kFlowDisflow = 1, kFlowAi = 2 };
enum { kStabOff = -1, kStabStill = 0, kStabZDirectional = 1, kStabFullDirectional = 2 };
enum { kParseAll = 1 | 4 | 8 | 16 | 256 | 512 | 65536 | 131072 };   // INSAssetParserOption All

static void say(NSString *fmt, ...) NS_FORMAT_FUNCTION(1, 2);
static void say(NSString *fmt, ...) {
    va_list ap;
    va_start(ap, fmt);
    NSString *s = [[NSString alloc] initWithFormat:fmt arguments:ap];
    va_end(ap);
    fprintf(stdout, "%s\n", s.UTF8String);
    fflush(stdout);
}

// The SDK's scratch files go into a folder beside the output, "<output> aside", which the app removes too if this
// program is stopped. In the Mac's own temporary folder they would stay for days.
static NSString *gAside;
static NSString *makeAside(NSString *output) {
    gAside = [output stringByAppendingString:@" aside"];
    [[NSFileManager defaultManager] createDirectoryAtPath:gAside withIntermediateDirectories:YES attributes:nil error:nil];
    return gAside;
}
static void removeAside(void) {
    if (gAside) [[NSFileManager defaultManager] removeItemAtPath:gAside error:nil];
}

@interface Watcher : NSObject <INSRExporter2ManagerDelegate>
@property (nonatomic) int lastPercent;
@property (nonatomic, weak) id exporter;
@property (nonatomic) BOOL debug;
@property (nonatomic) NSDate *started;
@end

@implementation Watcher
- (void)exporter2Manager:(INSExporter2Manager *)manager progress:(float)progress {
    if (self.lastPercent < 0 && self.exporter && self.debug) {
        id rm = [self.exporter valueForKey:@"renderModelType"];
        say(@"info running: opticalFlowType %@, dynamicStitchType %@, modelPath %@, sphereSlicesNum %@",
            [rm valueForKey:@"opticalFlowType"], [rm valueForKey:@"dynamicStitchType"], [rm valueForKey:@"modelPath"],
            [rm valueForKey:@"sphereSlicesNum"]);
    }
    int p = (int)(progress * 1000);
    if (p != self.lastPercent) {
        self.lastPercent = p;
        say(@"progress %.3f", progress);
    }
}
- (void)exporter2Manager:(INSExporter2Manager *)manager state:(INSExporter2State)state error:(NSError *)error {
    double secs = -[self.started timeIntervalSinceNow];
    removeAside();
    if (state == INSExporter2StateComplete) {
        say(@"done %.1f s", secs);
        exit(0);
    }
    say(@"error %ld state %ld: %@ (after %.1f s)", (long)error.code, (long)state,
        error.localizedDescription ?: @"no message", secs);
    exit(state == INSExporter2StateCancel ? 3 : 2);
}
- (void)exporter2Manager:(INSExporter2Manager *)manager correctOffset:(NSString *)correctOffset errorNum:(int)errorNum
                totalNum:(int)totalNum clipIndex:(int)clipIndex type:(NSString *)type {
}
@end

static int stitchPhoto(NSURL *input, NSString *output, int width, int height, NSInteger flow, NSString *model,
                       NSInteger protect, BOOL colorPlus, BOOL colorFusion) {
    if (flow == kFlowAi && !model) { say(@"error 1 --stitch aiflow needs --model DIR.mlmodelc"); return 1; }
    INSExportImageSimplify *ex = [INSExportImageSimplify new];
    ex.urls = @[input];
    if (width > 0 && height > 0) { ex.width = width; ex.height = height; }
    ex.renderType = kDisplayPlaneStitch;
    ex.opticalFlowType = flow;
    if (flow == kFlowAi) ex.aiStitchPath = model;
    if (protect >= 0) ex.protectType = (NSUInteger)protect;
    ex.colorPlus = colorPlus;
    ex.colorFusion = colorFusion;
    ex.assetCachePath = makeAside(output);
    say(@"info photo %dx%d, stitch %ld", ex.width, ex.height, (long)flow);
    NSDate *started = [NSDate date];
    id r = [ex exportImageWithInputUrl:input outputUrl:[NSURL fileURLWithPath:output]];
    removeAside();
    NSDictionary *a = [[NSFileManager defaultManager] attributesOfItemAtPath:output error:nil];
    if (r || !a || ![a fileSize]) {
        say(@"error 2 the photo was not stitched: %@", r ? [r description] : @"no output");
        return 2;
    }
    say(@"progress 1.000");
    say(@"done %.1f s", -[started timeIntervalSinceNow]);
    return 0;
}

static Watcher *gWatcher;
static INSExportSimplify *gExporter;

static void onSignal(int sig) {
    [gExporter cancel];
    removeAside();
    say(@"error 0 cancelled");
    exit(3);
}

int main(int argc, const char *argv[]) {
    @autoreleasepool {
        NSMutableArray<NSURL *> *inputs = [NSMutableArray array];
        NSString *output = nil, *model = nil, *log = nil;
        int width = 0, height = 0;
        double mbps = 0, startMs = -1, endMs = -1;
        NSInteger flow = kFlowDisflow, stab = kStabZDirectional, protect = -1;
        BOOL denoise = NO, colorPlus = NO, colorFusion = NO, allow10 = YES, debug = NO;
        for (__block int i = 1; i < argc; i++) {
            NSString *a = @(argv[i]);
            NSString *(^next)(void) = ^NSString *{
                if (i + 1 >= argc) { say(@"error 1 %@ needs a value", a); exit(1); }
                return @(argv[++i]);
            };
            if ([a isEqual:@"-o"]) output = next();
            else if ([a isEqual:@"--width"]) width = next().intValue;
            else if ([a isEqual:@"--height"]) height = next().intValue;
            else if ([a isEqual:@"--bitrate"]) mbps = next().doubleValue;
            else if ([a isEqual:@"--model"]) model = next();
            else if ([a isEqual:@"--log"]) log = next();
            else if ([a isEqual:@"--protect"]) protect = next().integerValue;
            else if ([a isEqual:@"--start"]) startMs = next().doubleValue;
            else if ([a isEqual:@"--end"]) endMs = next().doubleValue;
            else if ([a isEqual:@"--denoise"]) denoise = YES;
            else if ([a isEqual:@"--colorplus"]) colorPlus = YES;
            else if ([a isEqual:@"--colorfusion"]) colorFusion = YES;
            else if ([a isEqual:@"--8bit"]) allow10 = NO;
            else if ([a isEqual:@"--debug"]) debug = YES;
            else if ([a isEqual:@"--stitch"]) {
                NSString *v = next();
                flow = [v isEqual:@"dynamic"] ? kFlowDynamic : [v isEqual:@"aiflow"] ? kFlowAi : kFlowDisflow;
            } else if ([a isEqual:@"--stab"]) {
                NSString *v = next();
                stab = [v isEqual:@"off"] ? kStabOff : [v isEqual:@"still"] ? kStabStill
                     : [v isEqual:@"zdir"] ? kStabZDirectional : kStabFullDirectional;
            } else if ([a hasPrefix:@"-"]) { say(@"error 1 unknown option %@", a); return 1; }
            else [inputs addObject:[[PlainAddress alloc] initFileURLWithPath:a]];
        }
        if (!inputs.count || !output) {
            say(@"error 1 usage: ins-stitch IN.insv [IN_10.insv] -o OUT.mp4 [options], or IN.insp -o OUT.jpg");
            return 1;
        }
        // Older two-file cameras: the _00_ file must come first (it holds the stitching offset).
        [inputs sortUsingComparator:^NSComparisonResult(NSURL *x, NSURL *y) {
            return [x.lastPathComponent compare:y.lastPathComponent];
        }];
        if (log)
            [[INSRegisterLogCallback shareInstance] configLogKind:2 minLogLevel:3 optionalFullFilePath:log];
        if ([output.pathExtension.lowercaseString isEqual:@"jpg"])
            return stitchPhoto(inputs[0], output, width, height, flow, model, protect, colorPlus, colorFusion);

        INSVideoAsset *asset = [[INSVideoAsset alloc] initWithPath:inputs[0].path cacheDir:nil option:kParseAll];
        NSError *err = [asset open];
        if (err) { say(@"error %ld can't read the clip: %@", (long)err.code, err.localizedDescription); return 1; }
        size_t depth = [asset getVideoBitDepth];
        say(@"info source bit depth %zu", depth);

        gWatcher = [Watcher new];
        gWatcher.lastPercent = -1;
        Exporter *ex = [[Exporter alloc] initWithURLs:inputs outputUrl:[NSURL fileURLWithPath:output]];
        gExporter = ex;
        gWatcher.exporter = ex;
        gWatcher.debug = debug;
        if (width > 0 && height > 0) { ex.width = width; ex.height = height; }
        if (mbps > 0) ex.bitrate = (NSInteger)(mbps * 1e6);              // megabits per second
        ex.renderType = kDisplayPlaneStitch;
        ex.opticalFlowType = flow;
        if (flow == kFlowAi) {
            if (!model) { say(@"error 1 --stitch aiflow needs --model DIR.mlmodelc"); return 1; }
            ex.aiStitchPath = model;
        }
        ex.stabMode = stab;
        if (protect >= 0) ex.protectType = (NSUInteger)protect;
        ex.enableDenoise = denoise;
        ex.colorPlus = colorPlus;
        ex.colorFusion = colorFusion;
        ex.bitDepth10Export = allow10;
        ex.assetCachePath = makeAside(output);
        if (startMs >= 0) ex.startTimeMs = startMs;
        if (endMs > 0) ex.endTimeMs = endMs;
        ex.exportManagedelegate = gWatcher;
        // the stitching itself, on the render model (see Exporter); 8K exports want the finer sphere mesh
        NSMutableDictionary *rs = [@{@"opticalFlowType": @(flow), @"dynamicStitchType": @(kDynamicStitchVideo),
                                     @"preferDynamicVertex": @YES, @"isExportMode": @YES} mutableCopy];
        if (flow == kFlowDisflow) rs[@"opticalFlowResolutionLevel"] = @(kFlowLevelSlow);
        if (flow == kFlowAi) rs[@"modelPath"] = model;
        if (ex.width >= 5760) { rs[@"sphereSlicesNum"] = @200; rs[@"sphereStacksNum"] = @100; }
        ex.renderSettings = rs;
        [ex applyRenderSettings];
        if (debug) {
            id rm = [ex valueForKey:@"renderModelType"];
            for (NSString *k in @[@"cameraType", @"displayType", @"opticalFlowType", @"opticalFlowResolutionLevel",
                                  @"dynamicStitchType", @"preferDynamicVertex", @"modelPath", @"isExportMode",
                                  @"sphereSlicesNum", @"sphereStacksNum"])
                say(@"info render %@ = %@", k, [rm valueForKey:k]);
        }
        say(@"info export %dx%d, stitch %ld, stabilisation %ld, %s", ex.width, ex.height, (long)flow, (long)stab,
            ex.bitDepth10Export ? "10-bit" : "8-bit");

        signal(SIGTERM, onSignal);
        signal(SIGINT, onSignal);
        gWatcher.started = [NSDate date];
        err = [ex start];
        if (err) {
            removeAside();
            say(@"error %ld export did not start: %@", (long)err.code, err.localizedDescription);
            return 2;
        }
        [[NSRunLoop mainRunLoop] run];   // the delegate is called on the main thread; it exits the program
    }
    return 4;
}
