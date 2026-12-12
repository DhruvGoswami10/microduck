/* Standalone simulator. No device drivers, IPC, or command API. */
#include "onnxruntime_c_api.h"
#include <stdio.h>
#include <math.h>
#include <dlfcn.h>
static const OrtApi *ort;
static OrtSession *model[7];
static OrtEnv *env;
static OrtMemoryInfo *cpu;
static OrtSessionOptions *opt;
#define MUST(op) do { OrtStatus *status = ort->op; if(status){fprintf(stderr,"%s\n",ort->GetErrorMessage(status));ort->ReleaseStatus(status);exit(2);} } while(0)
int start(void){
    void *lib=dlopen("/opt/robot/feetech-ft5-r5/onnxruntime/libonnxruntime.so.1.28.0",RTLD_LOCAL|RTLD_NOW);
    if (!lib) {fprintf(stderr, "%s\n",dlerror());return 1;}
    const OrtApiBase* (*base)(void) = dlsym(lib,"OrtGetApiBase");
    if(!base || !(ort=base()->GetApi(ORT_API_VERSION))) return 2;
    MUST(CreateEnv(ORT_LOGGING_LEVEL_ERROR,"yoga-sim",&env));
    MUST(CreateSessionOptions(&opt));
    MUST(SetIntraOpNumThreads(opt,1));
    MUST(SetInterOpNumThreads(opt,1));
    MUST(CreateCpuMemoryInfo(OrtArenaAllocator, OrtMemTypeDefault, &cpu));
    return 0;
}
int load_model(int index,const char *filename){
    if(index<0 || index>=7 || model[index])return 3;
    MUST(CreateSession(env,filename,opt,&model[index]));
    return 0;
}
int predict(int index,float *obs,float *result){
    if(index<0 || index>=7 || !model[index])return 4;
    const int64_t input_shape[]={1,61},output_shape[]={1,14};
    const char *in_name[]={"obs"},*out_name[]={"actions"};
    OrtValue *in=NULL, *out=NULL;
    MUST(CreateTensorWithDataAsOrtValue(cpu,obs,61*sizeof(float),input_shape,2,ONNX_TENSOR_ELEMENT_DATA_TYPE_FLOAT,&in));
    MUST(CreateTensorWithDataAsOrtValue(cpu,result,14*sizeof(float),output_shape,2,ONNX_TENSOR_ELEMENT_DATA_TYPE_FLOAT,&out));
    const OrtValue *input[]={in};
    MUST(Run(model[index],NULL,in_name,input,1,out_name,1,&out));
    ort->ReleaseValue(in);
    ort->ReleaseValue(out);
    return 0;
}
void finish(void){
    for(int k=0;k<7;k++) if(model[k]) ort->ReleaseSession(model[k]);
    ort->ReleaseMemoryInfo(cpu);
    ort->ReleaseSessionOptions(opt);
    ort->ReleaseEnv(env);
}
