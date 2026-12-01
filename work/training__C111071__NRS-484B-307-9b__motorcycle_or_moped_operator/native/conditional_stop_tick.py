"""Post-tick controller binding for the two unselected straight stop variants."""

from conditional_stop_controller import request_brake


def variant_motion(relation, speed_mps, stop_established, observed_cycles,
                   conflict_present, reference, approach_control):
    """Use the imported map boundary and the last measured Native body state."""
    if ('source_map_sha256' in relation and
            relation['source_map_sha256'] != reference['map_sha256']):
        raise ValueError('Original body relation binds another imported map')
    binding = {
        'branch': reference['stop_reference_branch'],
        'map_sha256': reference['map_sha256'],
        'front_limit_y_m': reference['stop_reference_y_m'],
        'junction_entry_y_m': reference['junction_entry_y_m'],
    }
    front = (relation['front_y_m'] if 'front_y_m' in relation else
             reference['stop_reference_y_m'] - relation['front_to_stop_reference_m'])
    observation = {
        'frame': relation['video_frame'],
        'full_body_front_y_m': front,
        'speed_mps': speed_mps,
    }
    gate = request_brake(observation, binding, observed_cycles=observed_cycles,
                         conflict_present=conflict_present,
                         halt_verified=stop_established)
    motion = approach_control(reference['stop_reference_y_m'] -
                              observation['full_body_front_y_m'],
                              speed_mps, stop_established,
                              observed_cycles >= 2 and not gate['request_brake'])
    return {'throttle': motion['throttle'], 'brake': motion['brake'],
            'source_gate': gate}
