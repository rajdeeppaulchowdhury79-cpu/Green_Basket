(function ($) {
    "use strict";

    // Spinner
    var spinner = function () {
        setTimeout(function () {
            if ($('#spinner').length > 0) {
                $('#spinner').removeClass('show');
            }
        }, 1);
    };
    spinner(0);


    // Fixed Navbar
    $(window).scroll(function () {
        if ($(window).width() < 992) {
            if ($(this).scrollTop() > 55) {
                $('.fixed-top').addClass('shadow');
            } else {
                $('.fixed-top').removeClass('shadow');
            }
        } else {
            if ($(this).scrollTop() > 55) {
                $('.fixed-top').addClass('shadow').css('top', -55);
            } else {
                $('.fixed-top').removeClass('shadow').css('top', 0);
            }
        } 
    });
    
    
   // Back to top button
   $(window).scroll(function () {
    if ($(this).scrollTop() > 300) {
        $('.back-to-top').fadeIn('slow');
    } else {
        $('.back-to-top').fadeOut('slow');
    }
    });
    $('.back-to-top').click(function () {
        $('html, body').animate({scrollTop: 0}, 1500, 'easeInOutExpo');
        return false;
    });

    document.addEventListener('click', function (event) {
    var navbarCollapse = document.getElementById('navbarCollapse');
    var navbarToggler = document.querySelector(
        '.navbar-toggler[data-bs-target="#navbarCollapse"]'
    );

    if (!navbarCollapse || !navbarCollapse.classList.contains('show')) {
        return;
    }

    if (navbarToggler && navbarToggler.contains(event.target)) {
        return;
    }

    if (navbarCollapse.contains(event.target)) {
        return;
    }

    if (navbarToggler) {
        navbarToggler.click();
    }
});

    // vegetable carousel
    var vegetableCarouselOptions = {
        autoplay: true,
        smartSpeed: 1500,
        center: false,
        dots: true,
        loop: true,
        margin: 25,
        nav : true,
        navText : [
            '<i class="fas fa-arrow-left" aria-hidden="true"></i>',
            '<i class="fas fa-arrow-right" aria-hidden="true"></i>'
        ],
        responsiveClass: true,
        responsive: {
            0:{
                items:1
            },
            576:{
                items:1
            },
            768:{
                items:2
            },
            992:{
                items:3
            },
            1200:{
                items:4
            }
        }
    };

    $(".vegetable-carousel").each(function () {
        var $carousel = $(this);
        var $navContainer = $carousel
            .closest(".related-products-section")
            .find(".related-products-nav");
        var options = $.extend({}, vegetableCarouselOptions);

        if ($navContainer.length) {
            options.navContainer = $navContainer[0];
        }

        $carousel.owlCarousel(options);
    });

    $(".testimonial-carousel").owlCarousel({
        autoplay: true,
        smartSpeed: 1000,
        autoplayTimeout: 5000,
        autoplayHoverPause: true,
        loop: true,
        autoWidth: true,
        items: 1,
        slideBy: 1,
        margin: 24,
        dots: true,
        dotsEach: 1,
        dotsSpeed: 500,
        nav: true,
        navSpeed: 500,
        navText: [
            '<i class="fas fa-arrow-left" aria-hidden="true"></i>',
            '<i class="fas fa-arrow-right" aria-hidden="true"></i>'
        ]
    });


    // Modal Video
    $(document).ready(function () {
        var $videoSrc;
        $('.btn-play').click(function () {
            $videoSrc = $(this).data("src");
        });
        console.log($videoSrc);

        $('#videoModal').on('shown.bs.modal', function (e) {
            $("#video").attr('src', $videoSrc + "?autoplay=1&amp;modestbranding=1&amp;showinfo=0");
        })

        $('#videoModal').on('hide.bs.modal', function (e) {
            $("#video").attr('src', $videoSrc);
        })
    });
        function getCookie(name) {
            var cookies = document.cookie.split(';');
            for (var i = 0; i < cookies.length; i++) {
                var cookie = cookies[i].trim();
                if (cookie.indexOf(name + '=') === 0) {
                    return decodeURIComponent(cookie.substring(name.length + 1));
                }
            }
            return null;
        }

    // Wishlist functionality
    $(document).on('click', '.wish_list', function () {
        var $button = $(this);
        var $icon = $button.find('i');
            var csrfToken = getCookie('csrftoken')
                || $('#wishlist-csrf input[name="csrfmiddlewaretoken"]').val();

        $button.prop('disabled', true);
        $.ajax({
            type: 'POST',
            url: $button.data('wishlist-url'),
            data: {
                prod_id: $button.data('product-id')
            },
            headers: {
                'X-CSRFToken': csrfToken
            },
            success: function (data) {
                var isWishlisted = data.status === 'added';
                $button.attr('aria-pressed', isWishlisted);
                $button.attr(
                    'aria-label',
                    (isWishlisted ? 'Remove ' : 'Add ')
                        + $button.data('product-name')
                        + (isWishlisted ? ' from wishlist' : ' to wishlist')
                );
                $button.find('.wishlist-label').text(isWishlisted ? 'Wishlisted' : 'Wishlist');
                $button.toggleClass('text-danger', isWishlisted)
                    .toggleClass('text-muted', !isWishlisted);
                $icon.toggleClass('text-danger', isWishlisted)
                    .toggleClass('text-muted', !isWishlisted);
            },
            error: function (xhr) {
                var message = xhr.responseJSON && xhr.responseJSON.error
                    ? xhr.responseJSON.error
                    : 'Unable to update your wishlist. Please try again.';
                window.alert(message);
            },
            complete: function () {
                $button.prop('disabled', false);
            }
        });
    });
// Floating chat open/close
    $('#gb-chat-fab, #gb-chat-close').on('click', function () {
        $('#gb-chat-panel').slideToggle(180);
    });

    function addGbMsg(text, who) {
        var $box = $('#gb-chat-messages');
        var cls = who === 'user' ? 'gb-msg-user' : 'gb-msg-bot';
        $box.append($('<div></div>').addClass('gb-msg ' + cls).text(text));
        $box.scrollTop($box[0].scrollHeight);
    }

    $('#gb-chat-form').on('submit', function (e) {
        e.preventDefault();
        var $input = $('#gb-chat-input');
        var msg = ($input.val() || '').trim();
        var url = $('#gb-chat-messages').data('endpoint');
        var csrf = getCookie('csrftoken') || $(this).find('input[name="csrfmiddlewaretoken"]').val();
        if (!msg || !url) return;

        $input.val('');
        addGbMsg(msg, 'user');

        $.ajax({
            type: 'POST',
            url: url,
            contentType: 'application/json',
            headers: csrf ? { 'X-CSRFToken': csrf } : {},
            data: JSON.stringify({ message: msg }),
            success: function (res) { addGbMsg(res.reply || 'No reply.', 'bot'); },
            error: function () { addGbMsg('Sorry, I could not reach the helper right now.', 'bot'); }
        });
    });
})(jQuery);
