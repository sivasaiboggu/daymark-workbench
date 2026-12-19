// Optional one-shot Qwen2.5 text engine. No tools, controls or networking.
#include "llama.h"
#include <algorithm>
#include <iostream>
#include <iterator>
#include <memory>
#include <string>
#include <vector>
int main(int argc,char **argv) {
  if(argc!=2)return 2;
  std::string prompt{std::istreambuf_iterator<char>(std::cin),{}};
  if(prompt.empty()||prompt.size()>40000)return 2;
  llama_backend_init();
  auto mp=llama_model_default_params();mp.n_gpu_layers=0;
  using Model=std::unique_ptr<llama_model,decltype(&llama_model_free)>;
  Model model(llama_model_load_from_file(argv[1],mp),llama_model_free);
  if(!model)return 3;
  const auto* vocab=llama_model_get_vocab(model.get());
  std::vector<llama_token> tokens(4096);
  int n=llama_tokenize(vocab,prompt.data(),int(prompt.size()),tokens.data(),int(tokens.size()),false,true);
  if(n<=0||n>3500)return 4;
  auto cp=llama_context_default_params();cp.n_ctx=4096;cp.n_batch=512;cp.n_threads=3;cp.n_threads_batch=3;
  std::unique_ptr<llama_context,decltype(&llama_free)> ctx(llama_init_from_model(model.get(),cp),llama_free);
  if(!ctx)return 5;
  for(int start=0;start<n;start+=512) {
    auto in=llama_batch_get_one(tokens.data()+start,std::min(512,n-start));
    if(llama_decode(ctx.get(),in)!=0)return 6;
  }
  std::unique_ptr<llama_sampler,decltype(&llama_sampler_free)> sampler(llama_sampler_init_greedy(),llama_sampler_free);
  for(int generated=0;generated<192;generated++){
    auto token=llama_sampler_sample(sampler.get(),ctx.get(),-1);
    if(llama_vocab_is_eog(vocab,token))break;
    char piece[256];int size=llama_token_to_piece(vocab,token,piece,sizeof(piece),0,false);
    if(size<0)return 7;
    std::cout.write(piece,size);
    auto step=llama_batch_get_one(&token,1);
    if(llama_decode(ctx.get(),step)!=0)return 8;
  }
  return std::cout.good()?0:9;
}
