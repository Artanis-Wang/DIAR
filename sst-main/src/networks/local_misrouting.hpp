#ifndef BOOKSIM_LOCAL_MISROUTING_HPP
#define BOOKSIM_LOCAL_MISROUTING_HPP
#include "local_misrouting_policy.hpp"
class Configuration;
class Router;
class Flit;
class OutputSet;
namespace local_misrouting {
void Configure(const Configuration &config);
void RouteOfar(const Router *, const Flit *, int, OutputSet *, bool);
void RouteRlm(const Router *, const Flit *, int, OutputSet *, bool);
}
#endif
