#pragma once

#include <algorithm>
#include <exception>
#include <limits>
#include <omp.h>
#include <stdexcept>
#include <vector>

namespace multi_stage {
// Errors are captured inside the region; exceptions never cross OpenMP boundaries.
// All per-item storage must be allocated by the caller before entering this helper.
template <typename Function>
void parallel_items(std::size_t count, int threads, int& threads_actual, Function function) {
    if (count == 0) return;
    if (count > static_cast<std::size_t>(std::numeric_limits<long long>::max())) {
        throw std::runtime_error("Too many parallel work items");
    }
    threads = static_cast<int>(std::min<std::size_t>(std::max(1, threads), count));
    if (threads == 1) {
        for (std::size_t index = 0; index < count; ++index) function(index);
        return;
    }
    std::vector<std::exception_ptr> errors(count);
    int actual = 1;
    const auto total = static_cast<long long>(count);
#pragma omp parallel num_threads(threads) default(none) shared(function, errors, total) reduction(max:actual)
    {
        actual = omp_get_num_threads();
#pragma omp for schedule(dynamic, 1)
        for (long long index = 0; index < total; ++index) {
            try {
                function(static_cast<std::size_t>(index));
            } catch (...) {
                errors[static_cast<std::size_t>(index)] = std::current_exception();
            }
        }
    }
    threads_actual = std::max(threads_actual, actual);
    for (const auto& error : errors) {
        if (error) std::rethrow_exception(error);
    }
}
}  // namespace multi_stage
